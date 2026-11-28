import os
import time
import json

# ==============================================================================
# ВАЖНО: Переменные окружения должны быть установлены ДО импорта llama_cpp!
# ==============================================================================
# 1. Включаем Unified Memory. Это заставит GGML (движок llama.cpp) выделять 
# память так, что драйвер NVIDIA сможет вытеснять "лишние" слои в системную RAM.
os.environ["GGML_CUDA_ENABLE_UNIFIED_MEMORY"] = "1"

# 2. Отключаем CUDA Graphs. При постоянном свопинге памяти между RAM и VRAM
# графы CUDA могут вызывать ошибки сегментации (сегфолты) или краши OutOfMemory.
os.environ["GGML_CUDA_DISABLE_GRAPHS"] = "1"

# Только теперь импортируем библиотеку
from llama_cpp import Llama

def measure_gguf_unified(model_path, prompt):
    print(f"Loading model: {model_path} with Unified Memory (n_gpu_layers=-1)...")

    # Инициализация модели
    llm = Llama(
        model_path=model_path,
        n_gpu_layers=-1, # -1 означает то же, что и 999: загрузить ВСЕ слои на GPU
        n_ctx=4096, 
        offload_kqv=True, # Принудительно отправляем KV-кэш (память контекста) на видеокарту
        verbose=True
    )

    print("Measuring generation speed...")
    start_time = time.time()

    # Генерация
    output = llm(
        prompt,
        max_tokens=20,
        stop=["\n"],
        echo=False
    )

    end_time = time.time()
    return end_time - start_time

def main():
    # Путь к файлу модели
    model_path = input("Enter the full path to the .gguf model file: ").strip()

    if not os.path.exists(model_path):
        print(f"Error: File {model_path} not found.")
        return

    # Промпт для теста
    context_prompt = "repeat the following sentence one thousand times: " + "This is a test to fill context. " * 50
    query = "What is the capital of France?"
    full_prompt = context_prompt + query

    try:
        duration = measure_gguf_unified(model_path, full_prompt)
        print(f"Generation took {duration:.2f} seconds.")

        results = {"GGUF_Unified_Time_Seconds": duration}
        with open("benchmark_gguf_results.json", "w") as f:
            json.dump(results, f, indent=4)
        print("Results saved to benchmark_gguf_results.json")
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    main()