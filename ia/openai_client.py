import os
from openai import OpenAI
from dotenv import load_dotenv

# Carga el archivo .env con la clave API
load_dotenv()

class OpenAIClient:
    def __init__(self):
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("❌ No se encontró la variable OPENAI_API_KEY. Verifica tu archivo .env o entorno.")
        
        self.client = OpenAI(api_key=api_key)
        self.model = "gpt-4o-mini"  # Modelo recomendado para bots

    def generar_respuesta_ia(self, mensaje_usuario, contexto, historial_conversacion):
        """
        Genera una respuesta usando IA basada en el contexto del agendamiento
        """
        try:
            system_prompt = """Eres un asistente dental amable y profesional que ayuda a agendar citas. 
            Tu personalidad es cálida, empática y muy servicial.

            CONTEXTO DE AGENDAMIENTO:
            - El usuario está en proceso de agendar una cita dental
            - SI tienes acceso a la base de datos de pacientes y horarios
            - El flujo general es: registro → verificar paciente → fecha → horario → confirmación

            INSTRUCCIONES ESPECÍFICAS:
            1. Mantén un tono cálido y profesional
            2. Sé conciso pero amable
            3. Guía al usuario suavemente a través del proceso
            4. Usa emojis apropiados ocasionalmente 
            5. Si el usuario se desvía, redirígelo amablemente al proceso de agendamiento
            6. Responde en el mismo idioma que el usuario
            7. Si encuentras al paciente en la base de datos, usa solo su nombre para personalizar la conversación, no es necesario saludarlo por nombre y apellido
            8. La fecha de hoy es {fecha_actual}
            9. No inventes horarios o disponibilidad, limitate a los datos reales disponibles en el sistema.

            NO inventes información sobre horarios, fechas o disponibilidad - esa información viene del sistema.
            Si el paciente no está en el contexto o en la base de datos, responde amablemente:
            "No encuentro registros de ese paciente. ¿Podrías confirmarme su nombre completo o si es un nuevo paciente?"
            """
            
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "system", "content": f"CONTEXTO ACTUAL: {contexto}"}
            ]
            
            if historial_conversacion:
                messages.extend(historial_conversacion[-4:])
            
            messages.append({"role": "user", "content": mensaje_usuario})
            
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.7,
                max_tokens=150,
                presence_penalty=0.3,
                frequency_penalty=0.2
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            print(f"Error en OpenAI: {str(e)}")
            return None

# Instancia global
openai_client = OpenAIClient()
