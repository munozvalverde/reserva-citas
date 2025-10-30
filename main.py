from flask import Flask, request, Response
from twilio.twiml.messaging_response import MessagingResponse
from router.api import responder_mensaje

app = Flask(__name__)

@app.route("/whatsapp", methods=["POST"])
def whatsapp_webhook():
    if request.is_json:
        data = request.get_json()
        mensaje = data.get("mensaje", "").strip()
    else:
        mensaje = request.values.get("Body", "").strip()

    from_number = request.values.get("From", "")
    respuesta_texto = responder_mensaje(from_number, mensaje)

    # Responder a Twilio
    return f"""<?xml version="1.0" encoding="UTF-8"?> 
<Response>
    <Message>{respuesta_texto}</Message>
</Response>""", 200, {'Content-Type': 'application/xml'}


if __name__ == "__main__":
    app.run(debug=True, port=5000)
