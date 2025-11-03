import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

class OpenAIClient:
    def __init__(self):
        self.client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
        self.model = "gpt-4"  # o "gpt-3.5-turbo" para más económico
    
    def generar_respuesta(self, mensaje_usuario, contexto=None, historial=None):
        try:
            # Sistema de prompt para el agendamiento de citas
            system_prompt = """Eres un asistente virtual especializado en agendar citas dentales. 
Tu función es guiar a los usuarios para completar el proceso de agendamiento.

Sigue ESTE flujo exactamente:
1. Si el usuario es nuevo: pedir nombre completo y fecha de nacimiento
2. Si el usuario existe o ya dio sus datos: pedir fecha para la cita (formato YYYY-MM-DD)
3. Una vez con la fecha: mostrar horarios disponibles y pedir que seleccione uno
4. Confirmar la cita con un resumen

Mantén un tono amable y profesional. Responde de manera concisa."""
            
            messages = [
                {"role": "system", "content": system_prompt},
            ]
            
            # Agregar historial de conversación si existe
            if historial:
                messages.extend(historial)
            
            # Agregar contexto específico del agendamiento
            if contexto:
                context_message = f"Contexto actual: {contexto}"
                messages.append({"role": "system", "content": context_message})
            
            # Agregar el mensaje del usuario
            messages.append({"role": "user", "content": mensaje_usuario})
            
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.7,
                max_tokens=500
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            return f"Lo siento, hubo un error al procesar tu mensaje. Por favor, intenta nuevamente."

# Instancia global
openai_client = OpenAIClient()