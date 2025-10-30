from data.consultas import obtener_horarios_disponibles, buscar_o_crear_paciente, crear_cita
from datetime import datetime

class Chatbot:
    def __init__(self):
        self.sessiones = {}  # Guardar estado de conversación por número

    def procesar_mensaje(self, usuario, mensaje):
        mensaje = mensaje.strip()

        if usuario not in self.sessiones:
            self.sessiones[usuario] = {"estado": "inicio"}

        estado = self.sessiones[usuario]["estado"]

        # Paso 1: Inicio
        if estado == "inicio":
            self.sessiones[usuario]["estado"] = "esperando_fecha"
            return "Hola 👋. ¿Para qué fecha deseas tu cita? (Ejemplo: 2025-11-05)"

        # Paso 2: Esperando fecha
        elif estado == "esperando_fecha":
            fecha = mensaje
            self.sessiones[usuario]["fecha"] = fecha

            horarios = obtener_horarios_disponibles(fecha)

            if not horarios:
                return f"No hay horarios disponibles para {fecha}. Intenta otra fecha."

            # Guardar TODOS los horarios disponibles para la selección
            self.sessiones[usuario]["horarios_disponibles"] = horarios
            self.sessiones[usuario]["estado"] = "esperando_seleccion_horario"

            # Mostrar lista de horarios numerados
            lista = "\n".join([f"{i+1}. {h['hora_inicio']} - {h['hora_fin']}" for i, h in enumerate(horarios)])
            return f"Estos son los horarios disponibles para {fecha}:\n{lista}\n\nPor favor, responde con el número del horario que prefieres (1, 2, 3, etc.)."

        # Paso 3: Esperando selección de horario
        elif estado == "esperando_seleccion_horario":
            try:
                seleccion = int(mensaje.strip()) - 1
                horarios = self.sessiones[usuario]["horarios_disponibles"]
                
                if 0 <= seleccion < len(horarios):
                    horario_seleccionado = horarios[seleccion]
                    # Guardar el ID del horario seleccionado
                    self.sessiones[usuario]["horarioId"] = horario_seleccionado["id"]
                    self.sessiones[usuario]["estado"] = "esperando_nombre"
                    
                    return f"Has seleccionado el horario de {horario_seleccionado['hora_inicio']}. ¿Cuál es tu nombre completo?"
                else:
                    return "Número inválido. Por favor, elige un número de la lista."
                    
            except ValueError:
                return "Por favor, responde solo con el número del horario (1, 2, 3, etc.)."

        # Paso 4: Esperando nombre -> crear cita
        elif estado == "esperando_nombre":
            nombre = mensaje.title()
            fecha = self.sessiones[usuario]["fecha"]
            horario_id = self.sessiones[usuario]["horarioId"] 

            try:
                paciente_id = buscar_o_crear_paciente(nombre)
                cita_id = crear_cita(paciente_id, horario_id) 
                
                # Limpiar sesión
                self.sessiones[usuario]["estado"] = "inicio"
                
                return f"✅ ¡Cita reservada con éxito!\n\n📋 Resumen:\n• Paciente: {nombre}\n• Fecha: {fecha}\n• ID de cita: {cita_id}\n\n¡Te esperamos!"
                
            except Exception as e:
                return f"Error al agendar la cita: {str(e)}"

        else:
            self.sessiones[usuario]["estado"] = "inicio"
            return "No entendí tu mensaje. Vamos a empezar de nuevo."