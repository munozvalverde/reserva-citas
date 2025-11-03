from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from datetime import date
import requests
import json
import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("POSTGRESQL_CONNECTION_STRING")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False)

API_BASE_URL = "http://localhost:3000"  
CITAS_ENDPOINT = f"{API_BASE_URL}/api/citas"
API_TOKEN = os.getenv('API_TOKEN')

# Probar conexión
with engine.connect() as connection:
    print("Conexión exitosa a PostgreSQL")

# 🔹 AGREGAR ESTA FUNCIÓN
def buscar_paciente_por_telefono(celular):
    """
    Busca un paciente por número de celular
    """
    db = SessionLocal()
    try:
        print(f"🔍 Buscando paciente con celular: {celular}")
        
        sql = text("""
            SELECT id, nombre, fecha_nacimiento
            FROM pacientes 
            WHERE celular = :celular AND "deletedAt" IS NULL
            LIMIT 1
        """)
        result = db.execute(sql, {"celular": celular})
        paciente = result.fetchone()
        
        if paciente:
            print(f"✅ Paciente encontrado: {paciente[1]} (ID: {paciente[0]})")
            return {
                "id": paciente[0],
                "nombre": paciente[1],
                "fecha_nacimiento": paciente[2]
            }
        print(f"❌ No se encontró paciente con celular: {celular}")
        return None
    except Exception as e:
        print(f"❌ Error al buscar paciente: {e}")
        return None
    finally:
        db.close()

def obtener_horarios_disponibles(fecha):
    """
    Devuelve lista de diccionarios con los horarios disponibles para una fecha.
    Cada diccionario: {"id": int, "hora_inicio": "HH:MM:SS", "hora_fin": "HH:MM:SS", "dentista_id": int}
    """
    db = SessionLocal()
    try:
        # Normalizamos fecha a string YYYY-MM-DD
        if hasattr(fecha, "isoformat"):
            fecha_param = fecha.isoformat()
        else:
            fecha_param = str(fecha)

        sql = text("""
            SELECT hf.id,
                   h."horaInicio"  AS hora_inicio,
                   h."horaFin"     AS hora_fin,
                   hf."dentistaId" AS dentista_id
            FROM horario_fecha hf
            JOIN horario h ON h.id = hf."horarioId"
            WHERE hf.fecha = :fecha AND hf.disponible = TRUE
            ORDER BY h."horaInicio"
        """)
        result = db.execute(sql, {"fecha": fecha_param})
        rows = result.fetchall()

        horarios = []
        for r in rows:
            horarios.append({
                "id": r[0],
                "hora_inicio": str(r[1]),
                "hora_fin": str(r[2]),
                "dentista_id": r[3]
            })
        return horarios
    finally:
        db.close()

def buscar_o_crear_paciente(nombre, celular=None, fecha_nacimiento=None, email=None):
    """
    Busca un paciente por nombre (ILIKE) y devuelve su id (int).
    Si no existe, crea uno mínimo con fecha_nacimiento = today y celular por defecto.
    """
    db = SessionLocal()
    try:
        print(f"🔍 Buscando/creando paciente: {nombre}, celular: {celular}")
        
        # Si tenemos celular, buscar por celular primero
        if celular:
            sql_buscar = text("""
                SELECT id FROM pacientes 
                WHERE celular = :celular AND "deletedAt" IS NULL
                LIMIT 1
            """)
            fila = db.execute(sql_buscar, {"celular": celular}).fetchone()
            if fila:
                print(f"✅ Paciente encontrado por celular: {fila[0]}")
                return int(fila[0])

        # Búsqueda case-insensitive por nombre
        sql_buscar = text("""
            SELECT id
            FROM pacientes
            WHERE nombre ILIKE :q AND "deletedAt" IS NULL
            LIMIT 1
        """)
        fila = db.execute(sql_buscar, {"q": nombre}).fetchone()

        if fila:
            print(f"✅ Paciente encontrado por nombre: {fila[0]}")
            paciente_id = fila[0]
            return int(paciente_id)

        # Si no existe, crear con valores mínimos
        if celular is None:
            celular = '00000000'
        if email is None:
            email = None
        if fecha_nacimiento is None:
            fecha_nacimiento = date.today()

        print(f"🆕 Creando nuevo paciente: {nombre}, celular: {celular}")
        
        sql_insert = text("""
            INSERT INTO pacientes (nombre, fecha_nacimiento, celular, email)
            VALUES (:n, :fn, :c, :e)
            RETURNING id
        """)
        fila_insert = db.execute(sql_insert, {
            "n": nombre,
            "fn": fecha_nacimiento,
            "c": celular,
            "e": email
        }).fetchone()
        db.commit()
        
        nuevo_id = int(fila_insert[0])
        print(f"✅ Nuevo paciente creado con ID: {nuevo_id}")
        return nuevo_id
        
    except Exception as e:
        db.rollback()
        print(f"❌ Error en buscar_o_crear_paciente: {str(e)}")
        raise e
    finally:
        db.close()

def crear_cita(paciente_id, horario_fecha_id, consultorio="Consultorio 1", observaciones="Cita automática desde WhatsApp"):
    """
    Crea la cita usando el endpoint de tu API con autenticación
    """
    try:
        print(f"🎯 Creando cita - paciente_id: {paciente_id}, horario_id: {horario_fecha_id}")
        
        # Verificar token
        if not API_TOKEN:
            raise Exception("Token de API no configurado. Revisa tu archivo .env")

        # datos para el endpoint
        cita_data = {
            "estado": "Pendiente",
            "consultorio": consultorio,
            "observaciones": observaciones,
            "pacienteId": paciente_id,
            "horarioFechaId": horario_fecha_id
        }

        # Headers con autenticación
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'Authorization': f'Bearer {API_TOKEN}'  
        }

        print(f"📤 Enviando cita a API: {CITAS_ENDPOINT}")
        print(f"📝 Datos: {cita_data}")

        # Hacer la petición POST al endpoint
        response = requests.post(
            CITAS_ENDPOINT,
            data=json.dumps(cita_data),
            headers=headers,
            timeout=30
        )

        print(f"📥 Respuesta API: {response.status_code} - {response.text}")

        # Verificar si la petición fue exitosa
        if response.status_code == 201:
            cita_creada = response.json()
            print(f"✅ Cita creada exitosamente: {cita_creada['id']}")
            return cita_creada['id']
        elif response.status_code == 401:
            error_message = "Token inválido o expirado. Actualiza el token en .env"
            print(error_message)
            raise Exception(error_message)
        else:
            error_message = f"Error al crear cita: {response.status_code} - {response.text}"
            print(error_message)
            raise Exception(error_message)

    except requests.exceptions.RequestException as e:
        error_message = f"Error de conexión con la API: {str(e)}"
        print(error_message)
        raise Exception(error_message)
    except Exception as e:
        error_message = f"Error inesperado: {str(e)}"
        print(error_message)
        raise Exception(error_message)