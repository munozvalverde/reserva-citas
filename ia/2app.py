from data.consultas import obtener_horarios_disponibles, buscar_o_crear_paciente, crear_cita, buscar_paciente_por_telefono
from datetime import datetime, timedelta
import re
import os
from dotenv import load_dotenv
from openai_client import openai_client  # 👈 se importa tu cliente IA
load_dotenv() 

class Chatbot:
    def __init__(self):
        self.sessiones = {}

    def procesar_mensaje(self, usuario, mensaje):
        mensaje = mensaje.strip()
        numero_limpio = self._limpiar_numero(usuario)
        print(f"📱 Mensaje de {numero_limpio}: {mensaje}")

        # Inicializar sesión si no existe
        if numero_limpio not in self.sessiones:
            paciente = buscar_paciente_por_telefono(numero_limpio)
            if paciente:
                self.sessiones[numero_limpio] = {
                    "estado": "verificar_paciente_cita",
                    "paciente_actual": paciente,
                    "paciente_id": paciente["id"],
                    "nombre": paciente["nombre"],
                    "historial": []
                }
                respuesta = f"¡Hola {paciente['nombre']}! 👋 ¿La cita es para ti o para otra persona?"
            else:
                self.sessiones[numero_limpio] = {
                    "estado": "registro_nombre",
                    "numero": numero_limpio,
                    "historial": []
                }
                respuesta = "¡Hola! 👋 Veo que es tu primera vez. ¿Cuál es tu nombre completo?"
        else:
            estado = self.sessiones[numero_limpio]["estado"]
            print(f"🔍 Estado actual: {estado}")

            # === FLUJOS NORMALES ===
            respuesta = None
            if estado == "registro_nombre":
                self.sessiones[numero_limpio]["nombre"] = mensaje.title()
                self.sessiones[numero_limpio]["estado"] = "registro_fecha_nacimiento"
                respuesta = "Gracias. ¿Cuál es tu fecha de nacimiento? (Formato: AAAA-MM-DD)"

            elif estado == "registro_fecha_nacimiento":
                try:
                    datetime.strptime(mensaje, '%Y-%m-%d')
                    paciente_id = buscar_o_crear_paciente(
                        nombre=self.sessiones[numero_limpio]["nombre"],
                        celular=numero_limpio,
                        fecha_nacimiento=mensaje
                    )
                    self.sessiones[numero_limpio]["paciente_id"] = paciente_id
                    self.sessiones[numero_limpio]["estado"] = "verificar_paciente_cita"
                    respuesta = f"✅ ¡Registro completado! ¿La cita es para ti ({self.sessiones[numero_limpio]['nombre']}) o para otra persona?"
                except ValueError:
                    respuesta = "Formato de fecha incorrecto. Por favor usa AAAA-MM-DD (ej: 1990-05-15)"
                except Exception as e:
                    respuesta = f"Error en el registro: {str(e)}"

            elif estado == "verificar_paciente_cita":
                r = mensaje.lower()
                if any(p in r for p in ['yo', 'mi', 'para mi', 'mí']):
                    self.sessiones[numero_limpio]["estado"] = "solicitar_fecha"
                    paciente_nombre = self.sessiones[numero_limpio]["nombre"]
                    respuesta = f"Perfecto {paciente_nombre}! ¿Para qué fecha deseas tu cita? (Puedes decir 'hoy', 'mañana', o una fecha como 2025-11-05)"
                elif any(p in r for p in ['otra', 'otro', 'otra persona', 'alguien más']):
                    self.sessiones[numero_limpio]["estado"] = "solicitar_nombre_otro_paciente"
                    respuesta = "¿Para quién es la cita? Por favor, dime el nombre completo de la persona."
                else:
                    respuesta = "No entendí. ¿La cita es para ti o para otra persona? Responde 'para mí' o 'para otra persona'"

            elif estado == "solicitar_nombre_otro_paciente":
                self.sessiones[numero_limpio]["nombre_paciente_cita"] = mensaje.title()
                self.sessiones[numero_limpio]["estado"] = "solicitar_fecha"
                respuesta = f"Cita para {mensaje.title()}. ¿Para qué fecha? (Puedes decir 'hoy', 'mañana', o una fecha como 2025-11-05)"

            elif estado == "solicitar_fecha":
                fecha_interpretada = self._interpretar_fecha(mensaje)
                if not fecha_interpretada:
                    respuesta = "No entendí la fecha. Por favor usa 'hoy', 'mañana' o el formato AAAA-MM-DD (ej: 2025-11-05)"
                else:
                    hoy = datetime.now().date()
                    if fecha_interpretada < hoy:
                        respuesta = "No se pueden agendar citas para fechas pasadas. Por favor elige una fecha futura."
                    else:
                        self.sessiones[numero_limpio]["fecha_cita"] = fecha_interpretada.isoformat()
                        horarios = obtener_horarios_disponibles(fecha_interpretada)
                        if not horarios:
                            respuesta = f"No hay horarios disponibles para {fecha_interpretada}. ¿Podrías elegir otra fecha?"
                        else:
                            self.sessiones[numero_limpio]["horarios_disponibles"] = horarios
                            self.sessiones[numero_limpio]["estado"] = "seleccion_horario"
                            lista = "\n".join([f"{i+1}. {h['hora_inicio'][:5]} - {h['hora_fin'][:5]}" for i, h in enumerate(horarios)])
                            respuesta = f"Horarios disponibles para {fecha_interpretada}:\n{lista}\n\nResponde con el número del horario que prefieres."

            elif estado == "seleccion_horario":
                try:
                    seleccion = int(mensaje.strip()) - 1
                    horarios = self.sessiones[numero_limpio]["horarios_disponibles"]
                    if 0 <= seleccion < len(horarios):
                        horario_sel = horarios[seleccion]
                        self.sessiones[numero_limpio]["horario_id"] = horario_sel["id"]
                        self.sessiones[numero_limpio]["horario_info"] = horario_sel
                        self.sessiones[numero_limpio]["estado"] = "confirmar_cita"
                        nombre_cita = self.sessiones[numero_limpio].get("nombre_paciente_cita", self.sessiones[numero_limpio]["nombre"])
                        hora = horario_sel['hora_inicio'][:5]
                        fecha = self.sessiones[numero_limpio]["fecha_cita"]
                        respuesta = f"""✅ Perfecto! Resumen de la cita:

📋 Paciente: {nombre_cita}
📅 Fecha: {fecha}
⏰ Hora: {hora}

¿Confirmas la cita? (responde 'sí' o 'no')"""
                    else:
                        respuesta = "Número inválido. Por favor elige un número de la lista."
                except ValueError:
                    respuesta = "Por favor, responde solo con el número del horario."

            elif estado == "confirmar_cita":
                if mensaje.lower() in ['sí', 'si', 'yes', 'confirmo', 'ok']:
                    try:
                        if "nombre_paciente_cita" in self.sessiones[numero_limpio]:
                            paciente_id = buscar_o_crear_paciente(
                                nombre=self.sessiones[numero_limpio]["nombre_paciente_cita"],
                                celular=numero_limpio
                            )
                            nombre_cita = self.sessiones[numero_limpio]["nombre_paciente_cita"]
                        else:
                            paciente_id = self.sessiones[numero_limpio]["paciente_id"]
                            nombre_cita = self.sessiones[numero_limpio]["nombre"]

                        horario_id = self.sessiones[numero_limpio]["horario_id"]
                        fecha = self.sessiones[numero_limpio]["fecha_cita"]
                        cita_id = crear_cita(paciente_id, horario_id)
                        horario_info = self.sessiones[numero_limpio]["horario_info"]
                        hora = horario_info['hora_inicio'][:5]
                        self._limpiar_sesion_cita(numero_limpio)

                        respuesta = f"""🎉 ¡Cita confirmada!

📋 Resumen:
• Paciente: {nombre_cita}
• Fecha: {fecha}
• Hora: {hora}
• ID: {cita_id}

¡Te esperamos!"""
                    except Exception as e:
                        respuesta = f"Error al agendar la cita: {str(e)}"
                else:
                    self._limpiar_sesion_cita(numero_limpio)
                    respuesta = "Cita cancelada. Cuando quieras agendar una nueva cita, solo escríbeme."

            else:
                self.sessiones[numero_limpio] = {"estado": "verificar_paciente_cita"}
                respuesta = "No entendí tu mensaje. ¿En qué puedo ayudarte?"

        # === INTEGRACIÓN IA ===
        try:
            contexto = f"Estado actual: {self.sessiones[numero_limpio]['estado']}"
            historial = self.sessiones[numero_limpio].get("historial", [])
            respuesta_ia = openai_client.generar_respuesta_ia(respuesta, contexto, historial)
            if respuesta_ia:
                respuesta = respuesta_ia
            # Guardar mensaje en historial
            historial.append({"role": "user", "content": mensaje})
            historial.append({"role": "assistant", "content": respuesta})
            self.sessiones[numero_limpio]["historial"] = historial
        except Exception as e:
            print(f"⚠️ Error generando respuesta IA: {str(e)}")

        return respuesta

    def _limpiar_numero(self, numero):
        if ":" in numero:
            return numero.split(":")[1]
        return numero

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
        for fmt in ['%d/%m/%Y', '%d-%m-%Y']:
            try:
                return datetime.strptime(texto, fmt).date()
            except ValueError:
                pass
        return None

    def _limpiar_sesion_cita(self, numero):
        base = {
            "estado": "verificar_paciente_cita",
            "paciente_id": self.sessiones[numero].get("paciente_id"),
            "nombre": self.sessiones[numero].get("nombre"),
            "numero": numero,
            "historial": self.sessiones[numero].get("historial", [])
        }
        if "paciente_actual" in self.sessiones[numero]:
            base["paciente_actual"] = self.sessiones[numero]["paciente_actual"]
        self.sessiones[numero] = base
