# app/views.py
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
import time 
import random
import requests
import json
import math  # ДОБАВЬТЕ ЭТО
import datetime  # ДОБАВЬТЕ ЭТО
from concurrent import futures
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse

# URL основного Go сервиса для callback
# ВАЖНО: Проверьте на каком порту запущен Go сервер!
# Если порт 8080 занят Spring Boot, используйте другой порт для Go
CALLBACK_URL = "http://localhost:8080/api/async-callback"

# Секретный токен для авторизации (8+ байт)
CALLBACK_TOKEN = "async_secret_token_12345678"

# Создаем пул потоков (1 поток как в методичке)
executor = futures.ThreadPoolExecutor(max_workers=1)

# Мапа для хранения статусов задач
tasks_status = {}

def simulate_orbit_calculation(planet_name, calculation_date):
    """
    Симуляция расчета орбиты планеты на заданную дату
    """
    # Базовые расстояния планет от Солнца в астрономических единицах (AU)
    base_distances = {
        "Меркурий": 0.39,
        "Венера": 0.72,
        "Земля": 1.0,
        "Марс": 1.52,
        "Юпитер": 5.20,
        "Сатурн": 9.58,
        "Уран": 19.22,
        "Нептун": 30.05,
    }

    base_angle = 45.0
    base_distance = base_distances.get(planet_name, 1.0)
    
    # Добавляем вариацию в зависимости от даты для симуляции движения
    days_since_epoch = (calculation_date - datetime.datetime(2000, 1, 1)).days
    
    # Простая симуляция
    distance = base_distance + 0.1 * math.sin(days_since_epoch / 365.25 * 2 * 3.14159)
    angle = (base_angle + days_since_epoch * 0.9856) % 360
    
    return distance, angle

def get_world_calculation_result(world_id):
    """
    Аналог get_random_status из методички
    Выполняет "долгий расчет" 5-10 секунд для всей заявки
    """
    # Обновляем статус задачи
    tasks_status[world_id] = "calculating"
    
    # Задержка 5-10 секунд как в методичке
    time.sleep(random.uniform(5, 10))
    
    # Случайный результат расчета орбитальных параметров
    success = random.random() > 0.1  # 90% успеха
    
    if not success:
        # В случае ошибки генерируем исключение
        tasks_status[world_id] = "failed"
        raise Exception("Ошибка расчета орбитальных параметров")
    
    # Генерируем случайные результаты расчета
    total_distance = random.uniform(100, 10000)
    average_angle = random.uniform(0, 360)
    calculated_planets = random.randint(1, 10)
    
    # Подготавливаем детальные результаты для планет
    planets_results = []
    for i in range(calculated_planets):
        planet_name = f"Планета_{i+1}"
        distance, angle = simulate_orbit_calculation(planet_name, datetime.datetime.now())
        planets_results.append({
            "planet_id": i + 1,
            "planet_name": planet_name,
            "distance": round(distance, 2),
            "angle": round(angle, 2)
        })
    
    result = {
        "world_id": world_id,
        "success": True,
        "total_distance": round(total_distance, 2),
        "average_angle": round(average_angle, 2),
        "calculated_planets_count": calculated_planets,
        "planets": planets_results,
        "calculation_completed": True,
        "timestamp": datetime.datetime.now().isoformat()
    }
    
    tasks_status[world_id] = "completed"
    return result

def calculation_callback(task):
    """
    Коллбэк для отправки результата в основной Go сервис
    Аналог status_callback из методички
    """
    try:
        result = task.result()
        world_id = result["world_id"]
        print(f"✅ Расчет завершен для world_id={world_id}")
    except futures._base.CancelledError:
        return
    except Exception as e:
        # В случае ошибки отправляем результат с ошибкой
        print(f"❌ Ошибка расчета: {str(e)}")
        # Определяем ID из задачи (если возможно)
        world_id = 0
        # Попробуем извлечь world_id из аргументов задачи
        try:
            # Если задача имеет args атрибут
            if hasattr(task, 'args') and task.args:
                world_id = task.args[0]
        except:
            pass
            
        result = {
            "world_id": world_id,
            "success": False,
            "error": str(e),
            "calculation_completed": False,
            "timestamp": datetime.datetime.now().isoformat()
        }
        tasks_status[world_id] = "failed"
    
    try:
        # Формируем URL для callback
        callback_url = f"{CALLBACK_URL}/{result['world_id']}"
        
        # ОТЛАДОЧНЫЙ ВЫВОД
        print(f"🔑 DEBUG: Используемый токен: {CALLBACK_TOKEN}")
        print(f"🔑 DEBUG: Длина токена: {len(CALLBACK_TOKEN)} байт")
        
        # Подготавливаем данные для отправки
        answer = {
            "total_distance": result.get("total_distance", 0),
            "average_angle": result.get("average_angle", 0),
            "status": "completed" if result.get("success") else "failed",
            "token": CALLBACK_TOKEN,  # Вот этот токен отправляется
            "details": result,
            "success": result.get("success", False)
        }
        
        print(f"📤 Отправляем результат на {callback_url}")
        
        # Отправляем POST запрос в Go сервис
        response = requests.post(
            callback_url, 
            json=answer, 
            timeout=10,
            headers={'Content-Type': 'application/json'}
        )
        
        if response.status_code == 200:
            print(f"✅ Результат успешно отправлен в Go сервис")
        else:
            print(f"❌ Ошибка отправки: {response.status_code} - {response.text}")
            
    except Exception as e:
        print(f"❌ Ошибка при отправке callback: {str(e)}")

@csrf_exempt
@api_view(['POST'])
def start_calculation(request):
    """
    Обработчик POST-запроса для запуска асинхронного расчета
    """
    # В методичке: if "pk" in request.data.keys():
    # У нас: проверяем world_id
    data = json.loads(request.body) if request.body else {}
    
    if "world_id" in data:   
        world_id = data["world_id"]
        
        # Проверяем, не выполняется ли уже расчет для этого world_id
        if world_id in tasks_status and tasks_status[world_id] in ["calculating", "pending"]:
            return JsonResponse({
                "error": "Расчет уже выполняется для этой заявки",
                "world_id": world_id,
                "status": tasks_status[world_id]
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Запускаем долгую задачу в фоновом режиме
        # В методичке: task = executor.submit(get_random_status, id)
        task = executor.submit(get_world_calculation_result, world_id)
        
        # Добавляем world_id как атрибут для доступа в callback
        task.args = (world_id,)
        task.add_done_callback(calculation_callback)
        
        tasks_status[world_id] = "pending"
        
        print(f"🚀 Запущен асинхронный расчет для world_id={world_id}")
        
        # Сразу возвращаем ответ 200 OK как в методичке
        return JsonResponse({
            "message": "Асинхронный расчет запущен",
            "world_id": world_id,
            "status": "pending",
            "task_id": f"task_{world_id}",
            "timestamp": datetime.datetime.now().isoformat()
        }, status=status.HTTP_200_OK)
    
    return JsonResponse({
        "error": "Требуется параметр world_id"
    }, status=status.HTTP_400_BAD_REQUEST)

@api_view(['GET'])
def get_calculation_status(request, world_id=None):
    """Получение статуса расчета для конкретной заявки"""
    if world_id is not None:
        status_info = tasks_status.get(int(world_id), "not_found")
        return JsonResponse({
            "world_id": world_id,
            "status": status_info
        })
    
    # Если world_id не указан, возвращаем статусы всех задач
    return JsonResponse({
        "total_tasks": len(tasks_status),
        "tasks": tasks_status
    })

@api_view(['GET'])
def long_poll_status(request, world_id=None):
    """
    Long polling endpoint - ждет изменения статуса или таймаута
    Максимальное время ожидания: 30 секунд
    Проверка каждые 0.5 секунды
    """
    timeout = 30  # максимальное время ожидания в секундах
    check_interval = 0.5  # интервал проверки в секундах
    start_time = time.time()
    
    if world_id is not None:
        world_id = int(world_id)
        initial_status = tasks_status.get(world_id, "not_found")
        
        # Если задача уже завершена или не существует, возвращаем сразу
        if initial_status in ["completed", "failed", "not_found"]:
            return JsonResponse({
                "world_id": world_id,
                "status": initial_status,
                "changed": False,
                "message": "task_already_finished" if initial_status != "not_found" else "task_not_found"
            })
        
        # Long polling: ждем изменения статуса
        while (time.time() - start_time) < timeout:
            current_status = tasks_status.get(world_id, "not_found")
            
            # Если статус изменился на завершенный
            if current_status != initial_status:
                return JsonResponse({
                    "world_id": world_id,
                    "status": current_status,
                    "changed": True,
                    "message": "status_changed"
                })
            
            # Если задача завершилась
            if current_status in ["completed", "failed"]:
                return JsonResponse({
                    "world_id": world_id,
                    "status": current_status,
                    "changed": True,
                    "message": "task_completed"
                })
            
            time.sleep(check_interval)
        
        # Таймаут - возвращаем текущий статус
        return JsonResponse({
            "world_id": world_id,
            "status": tasks_status.get(world_id, "not_found"),
            "changed": False,
            "message": "timeout"
        })
    
    # Если world_id не указан, возвращаем ошибку
    return JsonResponse({
        "error": "world_id is required for long polling"
    }, status=status.HTTP_400_BAD_REQUEST)

@api_view(['GET'])
def health_check(request):
    """Проверка работоспособности сервиса"""
    return JsonResponse({
        'status': 'healthy',
        'service': 'Асинхронный расчет орбитальных данных (Django)',
        'methodology': 'Аналогично примеру из методички с акциями',
        'callback_url': CALLBACK_URL,
        'endpoints': {
            'start_calculation': 'POST /api/async/calculate/',
            'get_status': 'GET /api/async/status/<world_id>/ (short polling)',
            'long_poll_status': 'GET /api/async/long-poll/<world_id>/ (long polling)',
            'health_check': 'GET /api/async/health/'
        },
        'note': 'POST запрос должен содержать {"world_id": <id>}'
    })
