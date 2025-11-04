# Cambia esta línea si estás usando el chatbot con IA:
# from ia.chatbot_ia import ChatbotIA

# O usa el chatbot básico (si aún no tienes el de IA):
from ia.app import Chatbot
import requests

chatbot = Chatbot()

def responder_mensaje(usuario, mensaje):
    return chatbot.procesar_mensaje(usuario, mensaje)