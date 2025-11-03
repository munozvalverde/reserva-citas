from data.consultas import obtener_horarios_disponibles, buscar_o_crear_paciente, crear_cita, buscar_paciente_por_telefono
from datetime import datetime, timedelta
import re
import os
from dotenv import load_dotenv
load_dotenv() 

class Chatbot:
    def __init__(self):
        self.sessiones = {}

    def procesar_mensaje(self, usuario, mensaje):
        mensaje = mensaje.strip()
        
        # Limpiar número de teléfono (remover prefijos como "whatsapp:")
        numero_limpio = self._limpiar_numero(usuario)
        
        print(f"📱 Mensaje de {numero_limpio}: {mensaje}")

        # Inicializar sesión si no existe
        if numero_limpio not in self.sessiones:
            # Buscar paciente en la base de datos
            paciente = buscar_paciente_por_telefono(numero_limpio)
            
            if paciente:
                # Paciente encontrado - saludar por nombre
                self.sessiones[numero_limpio] = {
                    "estado": "verificar_paciente_cita",
                    "paciente_actual": paciente,
                    "paciente_id": paciente["id"],
                    "nombre": paciente["nombre"]
                }
                return f"¡Hola {paciente['nombre']}! 👋 ¿La cita es para ti o para otra persona?"
            else:
                # Nuevo paciente - pedir nombre
                self.sessiones[numero_limpio] = {
                    "estado": "registro_nombre",
                    "numero": numero_limpio
                }
                return "¡Hola! 👋 Veo que es tu primera vez. ¿Cuál es tu nombre completo?"

        estado = self.sessiones[numero_limpio]["estado"]
        print(f"🔍 Estado actual: {estado}")

        # FLUJO PARA NUEVOS PACIENTES
        if estado == "registro_nombre":
            self.sessiones[numero_limpio]["nombre"] = mensaje.title()
            self.sessiones[numero_limpio]["estado"] = "registro_fecha_nacimiento"
            return "Gracias. ¿Cuál es tu fecha de nacimiento? (Formato: AAAA-MM-DD)"

        elif estado == "registro_fecha_nacimiento":
            try:
                # Validar formato de fecha
                datetime.strptime(mensaje, '%Y-%m-%d')
                
                # Crear paciente
                paciente_id = buscar_o_crear_paciente(
                    nombre=self.sessiones[numero_limpio]["nombre"],
                    celular=numero_limpio,
                    fecha_nacimiento=mensaje
                )
                
                # Guardar en sesión
                self.sessiones[numero_limpio]["paciente_id"] = paciente_id
                self.sessiones[numero_limpio]["estado"] = "verificar_paciente_cita"
                
                return f"✅ ¡Registro completado! ¿La cita es para ti ({self.sessiones[numero_limpio]['nombre']}) o para otra persona?"
                
            except ValueError:
                return "Formato de fecha incorrecto. Por favor usa AAAA-MM-DD (ej: 1990-05-15)"
            except Exception as e:
                return f"❌ Error en el registro: {str(e)}"

        # VERIFICAR PARA QUIÉN ES LA CITA
        elif estado == "verificar_paciente_cita":
            respuesta = mensaje.lower()
            
            if any(palabra in respuesta for palabra in ['yo', 'mi', 'para mi', 'mí']):
                # Cita para el paciente actual
                self.sessiones[numero_limpio]["estado"] = "solicitar_fecha"
                paciente_nombre = self.sessiones[numero_limpio]["nombre"]
                return f"Perfecto {paciente_nombre}! ¿Para qué fecha deseas tu cita? (Puedes decir 'hoy', 'mañana', o una fecha como 2025-11-05)"
            
            elif any(palabra in respuesta for palabra in ['otra', 'otro', 'otra persona', 'alguien más']):
                # Cita para otra persona
                self.sessiones[numero_limpio]["estado"] = "solicitar_nombre_otro_paciente"
                return "¿Para quién es la cita? Por favor, dime el nombre completo de la persona."
            
            else:
                return "No entendí. ¿La cita es para ti o para otra persona? Responde 'para mí' o 'para otra persona'"

        # REGISTRO DE OTRO PACIENTE
        elif estado == "solicitar_nombre_otro_paciente":
            self.sessiones[numero_limpio]["nombre_paciente_cita"] = mensaje.title()
            self.sessiones[numero_limpio]["estado"] = "solicitar_fecha"
            return f"✅ Cita para {mensaje.title()}. ¿Para qué fecha? (Puedes decir 'hoy', 'mañana', o una fecha como 2025-11-05)"

        # SOLICITAR FECHA (con interpretación de fechas naturales)
        elif estado == "solicitar_fecha":
            fecha_interpretada = self._interpretar_fecha(mensaje)
            
            if not fecha_interpretada:
                return "No entendí la fecha. Por favor usa 'hoy', 'mañana' o el formato AAAA-MM-DD (ej: 2025-11-05)"
            
            # Verificar que no sea una fecha pasada
            hoy = datetime.now().date()
            if fecha_interpretada < hoy:
                return "No se pueden agendar citas para fechas pasadas. Por favor elige una fecha futura."
            
            self.sessiones[numero_limpio]["fecha_cita"] = fecha_interpretada.isoformat()
            
            # Obtener horarios disponibles
            horarios = obtener_horarios_disponibles(fecha_interpretada)
            
            if not horarios:
                return f"❌ No hay horarios disponibles para {fecha_interpretada}. ¿Podrías elegir otra fecha?"
            
            self.sessiones[numero_limpio]["horarios_disponibles"] = horarios
            self.sessiones[numero_limpio]["estado"] = "seleccion_horario"
            
            # Formatear lista de horarios
            lista_horarios = "\n".join([f"{i+1}. {h['hora_inicio'][:5]} - {h['hora_fin'][:5]}" for i, h in enumerate(horarios)])
            
            return f"📅 Horarios disponibles para {fecha_interpretada}:\n{lista_horarios}\n\nResponde con el número del horario que prefieres."

        # SELECCIÓN DE HORARIO
        elif estado == "seleccion_horario":
            try:
                seleccion = int(mensaje.strip()) - 1
                horarios = self.sessiones[numero_limpio]["horarios_disponibles"]
                
                if 0 <= seleccion < len(horarios):
                    horario_seleccionado = horarios[seleccion]
                    self.sessiones[numero_limpio]["horario_id"] = horario_seleccionado["id"]
                    self.sessiones[numero_limpio]["horario_info"] = horario_seleccionado
                    self.sessiones[numero_limpio]["estado"] = "confirmar_cita"
                    
                    # Determinar nombre para la cita
                    if "nombre_paciente_cita" in self.sessiones[numero_limpio]:
                        nombre_cita = self.sessiones[numero_limpio]["nombre_paciente_cita"]
                    else:
                        nombre_cita = self.sessiones[numero_limpio]["nombre"]
                    
                    hora = horario_seleccionado['hora_inicio'][:5]
                    fecha = self.sessiones[numero_limpio]["fecha_cita"]
                    
                    return f"""✅ Perfecto! Resumen de la cita:

📋 Paciente: {nombre_cita}
📅 Fecha: {fecha}
⏰ Hora: {hora}

¿Confirmas la cita? (responde 'sí' o 'no')"""
                else:
                    return "❌ Número inválido. Por favor elige un número de la lista."
                    
            except ValueError:
                return "❌ Por favor, responde solo con el número del horario."

        # CONFIRMAR CITA
        elif estado == "confirmar_cita":
            if mensaje.lower() in ['sí', 'si', 'yes', 'confirmo', 'ok']:
                try:
                    # Determinar qué paciente usar
                    if "nombre_paciente_cita" in self.sessiones[numero_limpio]:
                        # Es para otra persona - buscar o crear ese paciente
                        paciente_id = buscar_o_crear_paciente(
                            nombre=self.sessiones[numero_limpio]["nombre_paciente_cita"],
                            celular=numero_limpio  # Mismo teléfono de contacto
                        )
                        nombre_cita = self.sessiones[numero_limpio]["nombre_paciente_cita"]
                    else:
                        # Es para el paciente actual
                        paciente_id = self.sessiones[numero_limpio]["paciente_id"]
                        nombre_cita = self.sessiones[numero_limpio]["nombre"]
                    
                    horario_id = self.sessiones[numero_limpio]["horario_id"]
                    fecha = self.sessiones[numero_limpio]["fecha_cita"]
                    
                    # Crear la cita
                    cita_id = crear_cita(paciente_id, horario_id)
                    
                    # Obtener hora formateada
                    horario_info = self.sessiones[numero_limpio]["horario_info"]
                    hora_formateada = horario_info['hora_inicio'][:5]
                    
                    # Limpiar sesión (mantener datos básicos del usuario)
                    self._limpiar_sesion_cita(numero_limpio)
                    
                    return f"""🎉 ¡Cita confirmada!

📋 Resumen:
• Paciente: {nombre_cita}
• Fecha: {fecha}
• Hora: {hora_formateada}
• ID: {cita_id}

¡Te esperamos!"""
                    
                except Exception as e:
                    print(f"❌ Error al crear cita: {str(e)}")
                    return f"❌ Error al agendar la cita: {str(e)}"
            else:
                self._limpiar_sesion_cita(numero_limpio)
                return "❌ Cita cancelada. Cuando quieras agendar una nueva cita, solo escríbeme."

        else:
            self.sessiones[numero_limpio] = {"estado": "verificar_paciente_cita"}
            return "No entendí tu mensaje. ¿En qué puedo ayudarte?"

    def _limpiar_numero(self, numero):
        """Limpia el número de teléfono removiendo prefijos"""
        # Remover prefijos como "whatsapp:"
        if ":" in numero:
            return numero.split(":")[1]
        return numero

    def _interpretar_fecha(self, texto):
        """Interpreta fechas en lenguaje natural"""
        texto = texto.lower().strip()
        hoy = datetime.now().date()
        
        if texto in ['hoy', 'today', 'ahora']:
            return hoy
        elif texto in ['mañana', 'tomorrow']:
            return hoy + timedelta(days=1)
        elif texto in ['pasado mañana', 'day after tomorrow']:
            return hoy + timedelta(days=2)
        
        # Intentar parsear como fecha YYYY-MM-DD
        try:
            return datetime.strptime(texto, '%Y-%m-%d').date()
        except ValueError:
            pass
        
        # Intentar otros formatos de fecha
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
        """Limpia los datos de cita pero mantiene la sesión del usuario"""
        # Mantener datos básicos del usuario
        datos_base = {
            "estado": "verificar_paciente_cita",
            "paciente_id": self.sessiones[numero_limpio].get("paciente_id"),
            "nombre": self.sessiones[numero_limpio].get("nombre"),
            "numero": numero_limpio
        }
        
        # Si hay paciente actual, mantenerlo
        if "paciente_actual" in self.sessiones[numero_limpio]:
            datos_base["paciente_actual"] = self.sessiones[numero_limpio]["paciente_actual"]
        
        self.sessiones[numero_limpio] = datos_base