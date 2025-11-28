import simpy
import random
import statistics

# --- 1. DEFINICIÓN DE PARÁMETROS BASE ---
NUM_BOMBAS = 3       # c: Número de servidores (bombas) [cite: 11, 20]
LAMBDA = 10.0        # Tasa de llegada (autos/hora)
MU = 12.0            # Tasa de servicio por bomba (autos/hora)
ABANDONO_UMBRAL = 4  # N: Si hay más de N autos en cola, el siguiente cliente abandona 

TIEMPO_SIMULACION = 8.0  # Duración de la simulación en horas 
NUM_REPLICAS = 30        # Número de corridas para análisis estadístico 

# --- 2. RECOLECCIÓN DE MÉTRICAS (KPIs) ---
TIEMPOS_ESPERA = []  # Tiempo en cola (antes de ser atendido)
AUTOS_ATENDIDOS = 0
AUTOS_PERDIDOS = 0   # Por impaciencia (abandono)
TIEMPO_OCUPACION = [] # Tiempo total que cada bomba estuvo ocupada

# Función auxiliar para calcular el tiempo entre llegadas (distribución exponencial)
def tiempo_entre_llegadas():
    # Devuelve el tiempo en horas, basado en Lambda
    return random.expovariate(LAMBDA)

# Función auxiliar para calcular el tiempo de servicio (distribución exponencial)
def tiempo_de_servicio():
    # Devuelve el tiempo en horas, basado en Mu
    return random.expovariate(MU)

# --- 3. PROCESO PRINCIPAL: ESTACIÓN DE GASOLINA ---
class EstacionGasolina(object):
    def __init__(self, env, num_bombas, umbral_abandono):
        self.env = env
        # SimPy Resource para las bombas (servidores)
        self.bombas = simpy.Resource(env, num_bombas)
        self.umbral_abandono = umbral_abandono
        # Inicializa el tiempo ocupado para cada bomba
        global TIEMPO_OCUPACION
        TIEMPO_OCUPACION = [0] * num_bombas
        self.tiempo_inicio_servicio = {} # Almacena el tiempo de inicio para calcular la utilización

    def servir_auto(self, auto_id, bomba_id):
        """Simula el tiempo que toma llenar el tanque del auto."""
        service_time = tiempo_de_servicio()
        
        # Simulación del servicio
        yield self.env.timeout(service_time)
        
        # Acumular el tiempo de servicio para calcular la utilización de la bomba
        TIEMPO_OCUPACION[bomba_id] += service_time
        
        # print(f'{self.env.now:.2f}: Auto {auto_id} terminó servicio en Bomba {bomba_id}.')

# --- 4. PROCESO DEL AUTO (ENTIDAD) ---
def auto(env, auto_id, estacion):
    """Proceso de un auto desde que llega hasta que se va."""
    global AUTOS_ATENDIDOS, AUTOS_PERDIDOS

    llegada = env.now
    # print(f'{llegada:.2f}: Auto {auto_id} llegó.')

    # 1. Chequeo de abandono (Impaciencia) 
    # La longitud de la cola es el número de solicitudes en espera (env.now es el tiempo actual)
    if len(estacion.bombas.queue) >= estacion.umbral_abandono:
        AUTOS_PERDIDOS += 1
        # print(f'{llegada:.2f}: Auto {auto_id} ABANDONÓ. Cola actual: {len(estacion.bombas.queue)}')
        return # El auto se va

    # 2. Solicitud de la bomba
    with estacion.bombas.request() as req:
        yield req
        
        # Es atendido (la solicitud ha sido concedida)
        espera = env.now - llegada
        TIEMPOS_ESPERA.append(espera) # Acumula tiempo de espera
        
        # print(f'{env.now:.2f}: Auto {auto_id} entró a servicio. Espera: {espera:.2f} hrs.')

        # 3. Identificar qué bomba (servidor) lo atendió
        # NOTA: SimPy no proporciona el ID directo del recurso. Para fines de métricas de utilización
        # asumiremos que los recursos se toman en orden (0, 1, 2,...)
        bomba_id = (estacion.bombas.count - 1) % NUM_BOMBAS 

        # 4. Simulación del servicio [cite: 10]
        yield env.process(estacion.servir_auto(auto_id, bomba_id))

        AUTOS_ATENDIDOS += 1
        # print(f'{env.now:.2f}: Auto {auto_id} se fue del sistema.')

# --- 5. PROCESO DE LLEGADAS DE AUTOS ---
def fuente_llegadas(env, estacion):
    """Genera nuevos autos (entidades) que llegan a la estación."""
    auto_id = 0
    while True:
        # 1. Espera el tiempo entre llegadas (aleatorio, Poisson) [cite: 9]
        yield env.timeout(tiempo_entre_llegadas())
        
        # 2. Genera y lanza el proceso del nuevo auto
        auto_id += 1
        env.process(auto(env, auto_id, estacion))

# --- 6. FUNCIÓN DE EJECUCIÓN Y REPORTE ---
def ejecutar_replica(tiempo_simulacion):
    """Ejecuta una sola corrida de simulación y devuelve las métricas."""
    global AUTOS_ATENDIDOS, AUTOS_PERDIDOS, TIEMPOS_ESPERA, TIEMPO_OCUPACION
    
    # Reiniciar métricas para la nueva réplica
    TIEMPOS_ESPERA = []
    AUTOS_ATENDIDOS = 0
    AUTOS_PERDIDOS = 0
    TIEMPO_OCUPACION = [0] * NUM_BOMBAS

    env = simpy.Environment()
    estacion = EstacionGasolina(env, NUM_BOMBAS, ABANDONO_UMBRAL)
    
    # Iniciar la fuente de llegadas
    env.process(fuente_llegadas(env, estacion))
    
    # Correr la simulación por el tiempo definido
    env.run(until=tiempo_simulacion)

    # Cálculo de métricas
    llegadas_totales = AUTOS_ATENDIDOS + AUTOS_PERDIDOS
    tasa_abandono = (AUTOS_PERDIDOS / llegadas_totales) if llegadas_totales > 0 else 0
    
    # Utilización promedio de todas las bombas [cite: 30]
    utilizacion_promedio = sum(TIEMPO_OCUPACION) / (NUM_BOMBAS * tiempo_simulacion)
    
    # Tiempo de espera promedio [cite: 31]
    espera_promedio = statistics.mean(TIEMPOS_ESPERA) if TIEMPOS_ESPERA else 0.0

    return (espera_promedio, utilizacion_promedio, tasa_abandono, AUTOS_ATENDIDOS)

# --- 7. EJECUCIÓN DE MÚLTIPLES RÉPLICAS Y ANÁLISIS ---
resultados_espera = []
resultados_utilizacion = []
resultados_abandono = []

for i in range(NUM_REPLICAS):
    espera, utilizacion, abandono, _ = ejecutar_replica(TIEMPO_SIMULACION)
    resultados_espera.append(espera)
    resultados_utilizacion.append(utilizacion)
    resultados_abandono.append(abandono)

# Análisis final de los resultados de las 30 réplicas
print("="*60)
print(f"RESULTADOS DE LA SIMULACIÓN (M/M/{NUM_BOMBAS} con Abandono={ABANDONO_UMBRAL})")
print(f"Basado en {NUM_REPLICAS} réplicas de {TIEMPO_SIMULACION} horas cada una.")
print("="*60)

# El tiempo de espera promedio general del sistema [cite: 31]
espera_final = statistics.mean(resultados_espera)
# Error Estándar de la Media para la espera
se_espera = statistics.stdev(resultados_espera) / (NUM_REPLICAS**0.5)

# La utilización promedio de las bombas [cite: 30]
utilizacion_final = statistics.mean(resultados_utilizacion) * 100
# Error Estándar de la Media para la utilización
se_utilizacion = statistics.stdev(resultados_utilizacion) / (NUM_REPLICAS**0.5) * 100

# La tasa de abandono promedio [cite: 27, 32]
abandono_final = statistics.mean(resultados_abandono) * 100
# Error Estándar de la Media para el abandono
se_abandono = statistics.stdev(resultados_abandono) / (NUM_REPLICAS**0.5) * 100

print(f"| KPI (Key Performance Indicator)        | Valor Promedio | Error Estándar (SE) |")
print(f"|----------------------------------------|----------------|---------------------|")
print(f"| ⌛ Tiempo Promedio de Espera (hrs)      | {espera_final:.4f}     | ±{se_espera:.4f}           |")
print(f"| ⛽ Utilización Promedio de Bombas (%)   | {utilizacion_final:.2f}%     | ±{se_utilizacion:.2f}%           |")
print(f"| 🚶 Tasa de Abandono (Clientes Perdidos %)| {abandono_final:.2f}%     | ±{se_abandono:.2f}%           |")
print("="*60)