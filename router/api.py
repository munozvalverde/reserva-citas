from ia.app import Chatbot

chatbot = Chatbot()

def responder_mensaje(usuario, mensaje):
    """Devuelve la respuesta del chatbot para un usuario y mensaje dado."""
    return chatbot.procesar_mensaje(usuario, mensaje)
