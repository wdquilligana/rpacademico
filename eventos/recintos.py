"""Catálogo de lugares de eventos de Ecuador.

Al crear un evento, el administrador elige el lugar de esta lista y el sistema
sabe qué plano dibujar en la tienda (estadio, coliseo, plaza de toros, teatro o
escenario frontal) y qué localidades se usan normalmente ahí. Si el lugar no
está en la lista, se escribe a mano y se elige el tipo de plano.
"""

PLANOS = [
    ("estadio", "Estadio (cancha al centro)"),
    ("coliseo", "Coliseo (cancha con sillas y graderíos)"),
    ("toros", "Plaza de toros (ruedo circular)"),
    ("teatro", "Teatro o auditorio (platea, palcos y balcón)"),
    ("escenario", "Escenario frontal (centro de convenciones, parque, discoteca)"),
]

# (nombre, ciudad, plano, localidades habituales)
RECINTOS = [
    # Quito
    ("Estadio Olímpico Atahualpa", "Quito", "estadio", ["Tribuna", "Palco", "Preferencia", "General"]),
    ("Estadio Rodrigo Paz Delgado", "Quito", "estadio", ["Tribuna", "Palco", "Preferencia", "General"]),
    ("Estadio de Chillogallo", "Quito", "estadio", ["Tribuna", "General"]),
    ("Coliseo General Rumiñahui", "Quito", "coliseo", ["Butaca", "Palco", "Tribuna", "Preferencia", "General"]),
    ("Plaza de Toros Quito", "Quito", "toros", ["Ruedo VIP", "Barrera", "Preferencia", "General"]),
    ("Teatro Nacional Sucre", "Quito", "teatro", ["Luneta", "Palco", "Balcón"]),
    ("Teatro Bolívar", "Quito", "teatro", ["Platea", "Palco", "Balcón"]),
    ("Casa de la Música", "Quito", "teatro", ["Platea", "Palco", "Balcón"]),
    ("Ágora de la Casa de la Cultura", "Quito", "teatro", ["Preferencia", "General"]),
    ("Teatro Variedades", "Quito", "teatro", ["Platea", "Balcón"]),
    ("Centro de Convenciones Metropolitano", "Quito", "escenario", ["VIP", "Preferencia", "General"]),
    ("Centro de Convenciones Bicentenario", "Quito", "escenario", ["VIP", "General"]),
    ("Parque Bicentenario", "Quito", "escenario", ["VIP", "General"]),
    # Guayaquil y Samborondón
    ("Estadio Monumental Banco Pichincha", "Guayaquil", "estadio", ["Tribuna", "Palco", "Preferencia", "General"]),
    ("Estadio George Capwell", "Guayaquil", "estadio", ["Tribuna", "Palco", "Preferencia", "General"]),
    ("Coliseo Voltaire Paladines Polo", "Guayaquil", "coliseo", ["Butaca", "Palco", "Tribuna", "Preferencia", "General"]),
    ("Centro de Convenciones de Guayaquil", "Guayaquil", "escenario", ["VIP", "Preferencia", "General"]),
    ("Parque Samanes", "Guayaquil", "escenario", ["VIP", "General"]),
    ("Teatro Centro de Arte", "Guayaquil", "teatro", ["Platea", "Palco", "Balcón"]),
    ("Teatro Sánchez Aguilar", "Samborondón", "teatro", ["Platea", "Balcón"]),
    # Cuenca
    ("Estadio Alejandro Serrano Aguilar", "Cuenca", "estadio", ["Tribuna", "Palco", "Preferencia", "General"]),
    ("Coliseo Jefferson Pérez", "Cuenca", "coliseo", ["Butaca", "Tribuna", "Preferencia", "General"]),
    ("Teatro Pumapungo", "Cuenca", "teatro", ["Platea", "Balcón"]),
    # Otras ciudades
    ("Estadio Bellavista", "Ambato", "estadio", ["Tribuna", "Preferencia", "General"]),
    ("Estadio Jocay", "Manta", "estadio", ["Tribuna", "Preferencia", "General"]),
    ("Estadio Reina del Cisne", "Loja", "estadio", ["Tribuna", "Preferencia", "General"]),
]

CIUDADES = sorted({c for _, c, _, _ in RECINTOS})


def buscar(nombre):
    n = (nombre or "").strip().lower()
    return next(({"nombre": r[0], "ciudad": r[1], "plano": r[2], "localidades": r[3]} for r in RECINTOS if r[0].lower() == n), None)


def plano_de(evento):
    """Plano guardado en el evento; si no tiene, el del catálogo o uno deducido por el nombre."""
    if evento.get("tipo_recinto"):
        return evento["tipo_recinto"]
    r = buscar(evento.get("recinto"))
    if r:
        return r["plano"]
    from .asientos import tipo_recinto

    return tipo_recinto(evento.get("recinto"))
