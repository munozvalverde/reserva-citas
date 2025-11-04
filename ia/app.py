import os
from dotenv import load_dotenv
load_dotenv()

from data.consultas import obtener_horarios_disponibles, buscar_o_crear_paciente, crear_cita, buscar_paciente_por_telefono
from ia.openai_client import openai_client
from datetime import datetime, timedelta
import re
import time

class Chatbot:
    def __init__(self):
        self.sessiones = {}
        self.tiempo_expiracion = 3600  # 1 hora en segundos

    def procesar_mensaje(self, usuario, mensaje):
        print(f"RAW usuario recibido: '{usuario}'")
        print(f"RAW mensaje recibido: '{mensaje}'")
        mensaje = mensaje.strip()
        
        # Limpiar número de teléfono
        numero_limpio = self._limpiar_numero(usuario)
        print(f"Número limpio: '{numero_limpio}'")
    
        print(f"Sesiones activas ANTES: {list(self.sessiones.keys())}")
        
        print(f"Mensaje de {numero_limpio}: {mensaje}")

        # LIMPIAR SESIONES EXPIRADAS antes de procesar
        self._limpiar_sesiones_expiradas()

        # VERIFICAR SI LA SESIÓN EXISTE PERO ESTÁ EXPIRADA
        if numero_limpio in self.sessiones:
            ultimo_acceso = self.sessiones[numero_limpio].get("ultimo_acceso")
            if ultimo_acceso and (time.time() - ultimo_acceso > self.tiempo_expiracion):
                print(f"Sesión expirada para {numero_limpio}, creando nueva...")
                del self.sessiones[numero_limpio]  # Eliminar sesión expirada

        # Inicializar sesión si no existe o estaba expirada
        if numero_limpio not in self.sessiones:
            # ACTUALIZAR timestamp al crear nueva sesión
            paciente = buscar_paciente_por_telefono(numero_limpio)
            
            if paciente:
                self.sessiones[numero_limpio] = {
                    "estado": "verificar_paciente_cita",
                    "paciente_actual": paciente,
                    "paciente_id": paciente["id"],
                    "nombre": paciente["nombre"],
                    "historial": [],
                    "ultimo_acceso": time.time(),  # TIMESTAMP ACTUAL
                    "creado_en": time.time()       # CUÁNDO SE CREÓ
                }
                # IA para el saludo personalizado
                contexto = f"Usuario existente: {paciente['nombre']}. Acaba de iniciar conversación después de un tiempo."
                respuesta_ia = openai_client.generar_respuesta_ia(
                    mensaje_usuario=mensaje,
                    contexto=contexto,
                    historial_conversacion=[]
                )
                
                if respuesta_ia:
                    self._agregar_al_historial(numero_limpio, mensaje, respuesta_ia)
                    return respuesta_ia
                else:
                    return f"¡Hola {paciente['nombre']}! 👋 ¿En qué puedo ayudarte hoy?"
            else:
                self.sessiones[numero_limpio] = {
                    "estado": "registro_nombre",
                    "numero": numero_limpio,
                    "historial": [],
                    "ultimo_acceso": time.time(),  # TIMESTAMP ACTUAL
                    "creado_en": time.time()       # CUÁNDO SE CREÓ
                }
                # IA para el saludo inicial
                contexto = "Nuevo usuario. Primera vez que escribe."
                respuesta_ia = openai_client.generar_respuesta_ia(
                    mensaje_usuario=mensaje,
                    contexto=contexto,
                    historial_conversacion=[]
                )
                
                if respuesta_ia:
                    self._agregar_al_historial(numero_limpio, mensaje, respuesta_ia)
                    return respuesta_ia
                else:
                    return "¡Hola! 👋 ¿En qué puedo ayudarte hoy?"

        # ACTUALIZAR timestamp de último acceso
        self.sessiones[numero_limpio]["ultimo_acceso"] = time.time()

        estado = self.sessiones[numero_limpio]["estado"]
        historial = self.sessiones[numero_limpio]["historial"]
        print(f"Estado actual: {estado}")

        # PRIMERO: Lógica de negocio para cambios de estado simples
        respuesta_logica = self._procesar_logica_negocio(numero_limpio, mensaje, estado)
        if respuesta_logica:
            self._agregar_al_historial(numero_limpio, mensaje, respuesta_logica)
            return respuesta_logica

        # SEGUNDO: Acciones que REQUIEREN guardar en base de datos
        respuesta_critica = self._procesar_accion_critica(numero_limpio, mensaje, estado)
        if respuesta_critica:
            self._agregar_al_historial(numero_limpio, mensaje, respuesta_critica)
            return respuesta_critica

        # TERCERO: Para toda la conversación normal, usar IA
        contexto = self._generar_contexto_para_ia(numero_limpio, estado)
        respuesta_ia = openai_client.generar_respuesta_ia(
            mensaje_usuario=mensaje,
            contexto=contexto, 
            historial_conversacion=historial
        )
        
        if respuesta_ia:
            self._agregar_al_historial(numero_limpio, mensaje, respuesta_ia)
            return respuesta_ia
        else:
            # Respuesta de respaldo
            return "¡Claro! ¿En qué más puedo ayudarte con tu cita dental? 😊"

    def _procesar_logica_negocio(self, numero_limpio, mensaje, estado):
        """Maneja cambios de estado simples (NO guarda en BD)"""
        sesion = self.sessiones[numero_limpio]
        
        # SI EL USUARIO DICE "HOLA" O PALABRAS SIMILARES, REINICIAR
        if mensaje.lower() in ['hola', 'holi', 'hi', 'hello', 'buenos días', 'buenas tardes']:
            # Reiniciar sesión pero mantener datos del paciente
            if "paciente_actual" in sesion:
                nombre = sesion["paciente_actual"]["nombre"]
                sesion.update({
                    "estado": "verificar_paciente_cita",
                    "historial": []  # LIMPIAR HISTORIAL
                })
                return f"¡Hola {nombre}! 👋 ¿En qué puedo ayudarte hoy?"
            else:
                sesion.update({
                    "estado": "registro_nombre", 
                    "historial": []  # LIMPIAR HISTORIAL
                })
                return "¡Hola! 👋 ¿En qué puedo ayudarte hoy?"

        # SI EL USUARIO DICE "CITA" O "AGENDAR", REINICIAR FLUJO
        if any(palabra in mensaje.lower() for palabra in ['cita', 'agendar', 'reservar', 'horario']):
            if "paciente_actual" in sesion:
                nombre = sesion["paciente_actual"]["nombre"]
                sesion.update({
                    "estado": "verificar_paciente_cita",
                    "historial": []  # LIMPIAR HISTORIAL
                })
                return f"¡Claro {nombre}! 👋 ¿La cita es para ti o para otra persona?"
            else:
                sesion.update({
                    "estado": "registro_nombre",
                    "historial": []  # LIMPIAR HISTORIAL
                })
                return "¡Perfecto! 👋 Para agendar una cita, ¿cuál es tu nombre completo?"

        # CAMBIOS DE ESTADO SIMPLES
        if estado == "registro_nombre":
            sesion["nombre"] = mensaje.title()
            sesion["estado"] = "registro_fecha_nacimiento"
            return "¡Perfecto! 📝 ¿Cuál es tu fecha de nacimiento? (Formato: AAAA-MM-DD)"

        # VERIFICAR PARA QUIÉN ES LA CITA
        elif estado == "verificar_paciente_cita":
            respuesta = mensaje.lower()
            if any(palabra in respuesta for palabra in ['yo', 'mi', 'para mi', 'mí', 'para mí']):
                sesion["estado"] = "solicitar_fecha"
                return f"¡Perfecto {sesion['nombre']}! 🗓️ ¿Para qué fecha deseas tu cita?"
            elif any(palabra in respuesta for palabra in ['otra', 'otro', 'otra persona', 'alguien más']):
                sesion["estado"] = "solicitar_nombre_otro_paciente"
                return "👥 ¿Para quién es la cita? Por favor, dime el nombre completo:"

        # FECHA Y HORARIOS (solo presentación)
        elif estado == "solicitar_fecha":
            fecha_interpretada = self._interpretar_fecha(mensaje)
            if not fecha_interpretada:
                return None  # Dejar que la IA maneje esto
            
            hoy = datetime.now().date()
            if fecha_interpretada < hoy:
                return "No se pueden agendar citas para fechas pasadas. ¿Podrías elegir una fecha futura?"
            
            sesion["fecha_cita"] = fecha_interpretada.isoformat()
            horarios = obtener_horarios_disponibles(fecha_interpretada)
            
            if not horarios:
                return f"No hay horarios disponibles para {fecha_interpretada}. ¿Otra fecha?"
            
            sesion["horarios_disponibles"] = horarios
            sesion["estado"] = "seleccion_horario"
            
            lista_horarios = "\n".join([f"{i+1}. {h['hora_inicio'][:5]} - {h['hora_fin'][:5]}" for i, h in enumerate(horarios)])
            return f"📅 Horarios disponibles:\n{lista_horarios}\n\nElige el número que prefieres:"

        return None  # No hay lógica de negocio para este mensaje

    def _procesar_accion_critica(self, numero_limpio, mensaje, estado):
        """Procesa acciones que REQUIEREN guardar en base de datos. No le digas al usuario que lo estás haciendo.
        Sé conciso con tus respuestas."""
        sesion = self.sessiones[numero_limpio]
        
        print(f"PROCESANDO ACCIÓN CRÍTICA - Estado: {estado}, Mensaje: '{mensaje}'")
        
        # 1. REGISTRAR PACIENTE PRINCIPAL EN BD
        if estado == "registro_fecha_nacimiento":
            try:
                # Validar fecha
                datetime.strptime(mensaje, '%Y-%m-%d')
                
                # CREAR PACIENTE EN BD
                paciente_id = buscar_o_crear_paciente(
                    nombre=sesion["nombre"],
                    celular=numero_limpio,
                    fecha_nacimiento=mensaje
                )
                
                sesion["paciente_id"] = paciente_id
                sesion["estado"] = "verificar_paciente_cita"
                sesion["fecha_nacimiento"] = mensaje
                
                print(f"✅ PACIENTE PRINCIPAL CREADO - ID: {paciente_id}, Nombre: {sesion['nombre']}")
                
                return f"✅ ¡Registro completado, {sesion['nombre']}! ¿La cita es para ti o para otra persona?"
                
            except ValueError:
                return "Formato de fecha incorrecto. Usa AAAA-MM-DD (ej: 1990-05-15)"

        # 2. REGISTRAR PACIENTE DESTINO EN BD (CUANDO ES PARA OTRA PERSONA) - ¡CORREGIDO!
        elif estado == "solicitar_nombre_otro_paciente":
            nombre_paciente_cita = mensaje.title()
            
            try:
                # CORRECCIÓN: NO pasar fecha_nacimiento aquí, solo nombre y celular
                paciente_id = buscar_o_crear_paciente(
                    nombre=nombre_paciente_cita,
                    celular=numero_limpio  # Solo nombre y celular
                    # fecha_nacimiento se omite - se usará fecha por defecto
                )
                
                sesion["nombre_paciente_cita"] = nombre_paciente_cita
                sesion["paciente_id_cita"] = paciente_id
                sesion["estado"] = "solicitar_fecha"  # ✅ Cambia al estado correcto
                
                print(f"✅ PACIENTE DESTINO CREADO - ID: {paciente_id}, Nombre: {nombre_paciente_cita}")
                
                return f"✅ Cita para {nombre_paciente_cita}. ¿Para qué fecha deseas la cita?"
                
            except Exception as e:
                print(f"ERROR al crear paciente destino: {str(e)}")
                return f"Error al registrar el paciente: {str(e)}"

        # 3. GUARDAR SELECCIÓN DE HORARIO
        elif estado == "seleccion_horario":
            try:
                seleccion = int(mensaje.strip()) - 1
                horarios = sesion["horarios_disponibles"]
                
                if 0 <= seleccion < len(horarios):
                    horario = horarios[seleccion]
                    sesion["horario_id"] = horario["id"]
                    sesion["horario_info"] = horario
                    sesion["estado"] = "confirmar_cita"
                    
                    print(f"✅ HORARIO SELECCIONADO - ID: {horario['id']}, Hora: {horario['hora_inicio']}")
                    
                    # Mostrar resumen para confirmación
                    nombre_cita = sesion.get("nombre_paciente_cita", sesion["nombre"])
                    hora = horario['hora_inicio'][:5]
                    fecha = sesion["fecha_cita"]
                    
                    return f"""✅ ¡Excelente elección!

                    📋 Resumen:
                    • Paciente: {nombre_cita}
                    • Fecha: {fecha}
                    • Hora: {hora}

                    ¿Confirmamos la cita? 😊"""
                else:
                    return "Número inválido. Elige un número de la lista."
                    
            except ValueError:
                return "Por favor, responde con un número."

        # 4. CONFIRMAR Y GUARDAR CITA EN BD
        elif estado == "confirmar_cita":
            if mensaje.lower() in ['sí', 'si', 'yes', 'confirmo', 'ok', 'confirmar', 'vale']:
                try:
                    print(f"CONFIRMANDO CITA - Buscando datos...")
                    
                    # DETERMINAR QUÉ PACIENTE USAR
                    if "paciente_id_cita" in sesion:
                        paciente_id = sesion["paciente_id_cita"]
                        nombre_cita = sesion["nombre_paciente_cita"]
                        print(f"Usando paciente de cita: {nombre_cita} (ID: {paciente_id})")
                    else:
                        paciente_id = sesion["paciente_id"]
                        nombre_cita = sesion["nombre"]
                        print(f"Usando paciente principal: {nombre_cita} (ID: {paciente_id})")
                    
                    horario_id = sesion["horario_id"]
                    fecha = sesion["fecha_cita"]
                    hora = sesion["horario_info"]['hora_inicio'][:5]
                    
                    print(f"Creando cita - Paciente: {paciente_id}, Horario: {horario_id}")
                    
                    # CREAR CITA EN BD
                    cita_id = crear_cita(paciente_id, horario_id)
                    
                    print(f"✅ CITA CREADA - ID: {cita_id}")
                    
                    # Limpiar sesión después de confirmar
                    self._limpiar_sesion_cita(numero_limpio)
                    
                    return f"""🎉 ¡Cita confirmada!

                    📋 Detalles:
                    • Paciente: {nombre_cita}
                    • Fecha: {fecha}
                    • Hora: {hora}
                    • ID: {cita_id}

                    ¡Te esperamos! 😄"""
                    
                except Exception as e:
                    print(f"ERROR al crear cita: {str(e)}")
                    return f"Error al agendar la cita: {str(e)}"
            else:
                # Cancelar cita
                self._limpiar_sesion_cita(numero_limpio)
                print("CITA CANCELADA por usuario")
                return "Cita cancelada. ¡Estaré aquí cuando necesites agendar! 😊"

        return None  # No hay acción crítica para este mensaje

    def _limpiar_sesiones_expiradas(self):
        """Elimina sesiones que no se han usado por más de tiempo_expiracion"""
        ahora = time.time()
        sesiones_a_eliminar = []
        
        for numero, sesion in self.sessiones.items():
            ultimo_acceso = sesion.get("ultimo_acceso", 0)
            if ahora - ultimo_acceso > self.tiempo_expiracion:
                sesiones_a_eliminar.append(numero)
                print(f"🧹 Eliminando sesión expirada: {numero}")
        
        for numero in sesiones_a_eliminar:
            del self.sessiones[numero]

    def _generar_contexto_para_ia(self, numero_limpio, estado):
        """Proporciona contexto específico a la IA incluyendo datos de BD"""
        sesion = self.sessiones[numero_limpio]
        
        contexto = f"Eres un asistente dental amable. Estado actual: {estado}. "
        
        # Agregar información específica según el estado
        if estado == "verificar_paciente_cita":
            contexto += f"El usuario se llama {sesion.get('nombre')}. "
            contexto += "Pregunta si la cita es para él o para otra persona."
        
        elif estado == "solicitar_nombre_otro_paciente":
            contexto += "El usuario indicó que la cita es para otra persona. Pide el nombre completo."
        
        elif estado == "solicitar_fecha":
            if "nombre_paciente_cita" in sesion:
                contexto += f"Cita para {sesion.get('nombre_paciente_cita')}. Pide fecha deseada."
            else:
                contexto += f"Cita para {sesion.get('nombre')}. Pide fecha deseada."
        
        elif estado == "seleccion_horario":
            contexto += f"Usuario eligiendo horario para {sesion.get('fecha_cita')}. "
            contexto += f"Mostraste {len(sesion.get('horarios_disponibles', []))} opciones de horarios."
        
        elif estado == "confirmar_cita":
            contexto += "Usuario confirmando cita. Muestra resumen y pide confirmación final."
        
        contexto += " Usa un tono cálido y profesional. Emojis apropiados son bienvenidos. Responde en el idioma del usuario."
        
        print(f"CONTEXTO PARA IA: {contexto}")
        return contexto

    def _agregar_al_historial(self, numero_limpio, mensaje_usuario, respuesta_asistente):
        """Mantiene el historial de conversación"""
        self.sessiones[numero_limpio]["historial"].append({
            "role": "user", 
            "content": mensaje_usuario
        })
        self.sessiones[numero_limpio]["historial"].append({
            "role": "assistant", 
            "content": respuesta_asistente
        })
        
        # Mantener solo últimos 6 mensajes (3 interacciones)
        if len(self.sessiones[numero_limpio]["historial"]) > 6:
            self.sessiones[numero_limpio]["historial"] = self.sessiones[numero_limpio]["historial"][-6:]

    def _limpiar_numero(self, numero):
        """Limpia el número de teléfono para formato consistente"""
        print(f"DEBUG - _limpiar_numero recibió: '{numero}' (tipo: {type(numero)})")
        
        # Si es None o vacío
        if not numero:
            return "unknown"
        
        # Convertir a string
        numero_str = str(numero).strip()
        
        # Caso 1: Formato Twilio "whatsapp:+593..."
        if "whatsapp:" in numero_str.lower():
            partes = numero_str.split(":")
            if len(partes) > 1:
                numero_str = partes[1]  # Toma lo después de "whatsapp:"
            print(f"DEBUG - Formato Twilio detectado, limpio: '{numero_str}'")
        
        # Remover todos los caracteres no numéricos (excepto + al inicio)
        if numero_str.startswith('+'):
            # Mantener el + inicial y solo números después
            codigo_pais = '+'
            resto = ''.join(c for c in numero_str[1:] if c.isdigit())
            numero_limpio = codigo_pais + resto
        else:
            # Solo números
            numero_limpio = ''.join(c for c in numero_str if c.isdigit())
        
        print(f"Número limpio final: '{numero_limpio}'")
        return numero_limpio

    def _interpretar_fecha(self, texto):
        texto = texto.lower().strip()
        hoy = datetime.now().date()
        
        if texto in ['hoy', 'today', 'ahora']:
            return hoy
        elif texto in ['mañana', 'tomorrow']:
            return hoy + timedelta(days=1)
        elif texto in ['pasado mañana', 'day after tomorrow']:
            return hoy + timedelta(days=2)
        
        try:
            return datetime.strptime(texto, '%Y-%m-%d').date()
        except ValueError:
            pass
        
        try:
            return datetime.strptime(texto, '%d/%m/%Y').date()
        except ValueError:
            pass
            
        try:
            return datetime.strptime(texto, '%d-%m-%Y').date()
        except ValueError:
            pass
            
        return None

    def _limpiar_sesion_cita(self, numero_limpio):
        datos_base = {
            "estado": "verificar_paciente_cita",
            "paciente_id": self.sessiones[numero_limpio].get("paciente_id"),
            "nombre": self.sessiones[numero_limpio].get("nombre"),
            "numero": numero_limpio,
            "historial": self.sessiones[numero_limpio].get("historial", [])
        }
        
        if "paciente_actual" in self.sessiones[numero_limpio]:
            datos_base["paciente_actual"] = self.sessiones[numero_limpio]["paciente_actual"]
        
        self.sessiones[numero_limpio] = datos_base