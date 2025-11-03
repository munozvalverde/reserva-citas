from data.consultas import obtener_horarios_disponibles, buscar_o_crear_paciente, crear_cita, buscar_paciente_por_telefono
from ia.openai_client import openai_client
from datetime import datetime

class ChatbotIA:
    def __init__(self):
        self.sessiones = {}
        self.openai_client = openai_client
    
    def procesar_mensaje(self, usuario, mensaje):
        mensaje = mensaje.strip()
        
        # Inicializar sesión si no existe
        if usuario not in self.sessiones:
            # Verificar si el usuario existe en la base de datos
            paciente_existente = buscar_paciente_por_telefono(usuario)
            if paciente_existente:
                self.sessiones[usuario] = {
                    "estado": "agendar_fecha",
                    "paciente_id": paciente_existente["id"],
                    "nombre": paciente_existente["nombre"],
                    "historial": []
                }
            else:
                self.sessiones[usuario] = {
                    "estado": "registro",
                    "historial": []
                }
        
        sesion = self.sessiones[usuario]
        
        # 🔹 PRIMERO: Manejar lógica específica de agendamiento
        respuesta_automatica = self._procesar_logica_agendamiento(usuario, mensaje, sesion)
        if respuesta_automatica:
            # Agregar al historial
            sesion["historial"].append({"role": "user", "content": mensaje})
            sesion["historial"].append({"role": "assistant", "content": respuesta_automatica})
            return respuesta_automatica
        
        # 🔹 SEGUNDO: Si no hay lógica específica, usar IA
        contexto = self._generar_contexto(sesion)
        historial = sesion.get("historial", [])[-6:]  # Últimas 3 interacciones
        
        respuesta_ia = self.openai_client.generar_respuesta(
            mensaje_usuario=mensaje,
            contexto=contexto,
            historial=historial
        )
        
        # Actualizar historial
        sesion["historial"].append({"role": "user", "content": mensaje})
        sesion["historial"].append({"role": "assistant", "content": respuesta_ia})
        
        return respuesta_ia
    
    def _procesar_logica_agendamiento(self, usuario, mensaje, sesion):
        """Maneja la lógica específica del agendamiento"""
        estado = sesion.get("estado")
        
        # Detectar si el usuario quiere agendar una cita
        if any(palabra in mensaje.lower() for palabra in ['cita', 'agendar', 'reservar', 'horario']):
            sesion["estado"] = "agendar_fecha"
            return "¡Claro! Con gusto te ayudo a agendar una cita. ¿Para qué fecha la deseas? (Formato: YYYY-MM-DD)"
        
        # Procesar fecha de cita
        if estado == "agendar_fecha" and self._es_fecha_valida(mensaje):
            fecha = mensaje
            horarios = obtener_horarios_disponibles(fecha)
            
            if not horarios:
                return f"No hay horarios disponibles para {fecha}. ¿Podrías elegir otra fecha?"
            
            sesion["fecha"] = fecha
            sesion["horarios_disponibles"] = horarios
            sesion["estado"] = "seleccion_horario"
            
            lista_horarios = "\n".join([f"{i+1}. {h['hora_inicio'][:5]} - {h['hora_fin'][:5]}" for i, h in enumerate(horarios)])
            return f"📅 Horarios disponibles para {fecha}:\n{lista_horarios}\n\nPor favor, responde con el número del horario que prefieres."
        
        # Procesar selección de horario
        if estado == "seleccion_horario":
            try:
                seleccion = int(mensaje.strip()) - 1
                horarios = sesion["horarios_disponibles"]
                
                if 0 <= seleccion < len(horarios):
                    horario = horarios[seleccion]
                    sesion["horario_id"] = horario["id"]
                    sesion["horario_info"] = horario
                    sesion["estado"] = "confirmar_cita"
                    
                    return f"✅ Has seleccionado el horario de {horario['hora_inicio'][:5]}. ¿Confirmas la cita? (responde 'sí' o 'no')"
            except ValueError:
                pass
        
        # Confirmar cita
        if estado == "confirmar_cita" and mensaje.lower() in ['sí', 'si', 'yes', 'confirmo']:
            try:
                # Crear paciente si no existe
                if "paciente_id" not in sesion:
                    # En un flujo real, aquí pedirías el nombre
                    return "Para completar la reserva, necesito tu nombre completo."
                
                paciente_id = sesion["paciente_id"]
                horario_id = sesion["horario_id"]
                fecha = sesion["fecha"]
                
                cita_id = crear_cita(paciente_id, horario_id)
                hora = sesion["horario_info"]['hora_inicio'][:5]
                
                # Limpiar sesión de cita
                sesion["estado"] = "inicio"
                for key in ["fecha", "horarios_disponibles", "horario_id", "horario_info"]:
                    sesion.pop(key, None)
                
                return f"🎉 ¡Cita confirmada!\n\n📋 Resumen:\n• Fecha: {fecha}\n• Hora: {hora}\n• ID: {cita_id}\n\n¡Te esperamos!"
                
            except Exception as e:
                return f"❌ Error al agendar la cita: {str(e)}"
        
        return None
    
    def _generar_contexto(self, sesion):
        """Genera contexto para la IA basado en el estado actual"""
        estado = sesion.get("estado", "inicio")
        contexto = f"Estado actual: {estado}. "
        
        if estado == "agendar_fecha":
            contexto += "El usuario está eligiendo fecha para la cita."
        elif estado == "seleccion_horario":
            contexto += f"El usuario está eligiendo horario para la fecha {sesion.get('fecha')}."
        elif estado == "confirmar_cita":
            contexto += f"El usuario está confirmando la cita para {sesion.get('fecha')} a las {sesion.get('horario_info', {}).get('hora_inicio', '')[:5]}."
        
        if "nombre" in sesion:
            contexto += f" El usuario se llama {sesion['nombre']}."
        
        return contexto
    
    def _es_fecha_valida(self, texto):
        """Verifica si el texto es una fecha válida"""
        try:
            datetime.strptime(texto, '%Y-%m-%d')
            return True
        except ValueError:
            return False