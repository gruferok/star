
import time
import requests
import json
import os
from airllm import AutoModel
import torch

def measure_ollama(prompt):
    print("Measuring Ollama (rvn:q8_0)...")
    start_time = time.time()
    # Увеличил таймаут до 3600 секунд (1 час)
    response = requests.post("http://localhost:11434/api/generate", json={
        "model": "rvn:q8_0",
        "prompt": prompt,
        "stream": False
    }, timeout=3600)
    end_time = time.time()
    return end_time - start_time

def measure_airllm(prompt, model_path):
    print("Loading model via AirLLM...")
    # AirLLM ожидает путь к директории с весами HF (config.json, safetensors)
    model = AutoModel.from_pretrained(model_path)

    print("Measuring AirLLM...")
    start_time = time.time()
    # Используем параметры генерации
    input_tokens = model.tokenizer(prompt, return_tensors="pt")
    generation_output = model.generate(
        input_tokens.input_ids.cuda(),
        max_new_tokens=20,
        use_cache=True
    )
    end_time = time.time()
    return end_time - start_time

def main():
    # Setup for 128k context test
    context_prompt = "repeat the following sentence one thousand times: " + "This is a test to fill context. " * 500
    query = "What is the capital of France?"
    full_prompt = context_prompt + query

    results = {}

    # Measure Ollama
    try:
        results["Ollama"] = measure_ollama(full_prompt)
    except Exception as e:
        results["Ollama"] = f"Error: {e}"

    # Measure AirLLM
    # ВНИМАНИЕ: Укажите путь к ПАПКЕ с весами HuggingFace (не GGUF!)
    model_path = input("Enter the path to the HuggingFace model weights folder: ").strip()

    if os.path.exists(model_path):
        try:
            results["AirLLM"] = measure_airllm(full_prompt, model_path)
        except Exception as e:
            results["AirLLM"] = f"Error: {e}"
    else:
        results["AirLLM"] = f"Model path {model_path} not found."

    # Save results
    with open("benchmark_results.json", "w") as f:
        json.dump(results, f, indent=4)
    print("Results saved to benchmark_results.json")

if __name__ == "__main__":
    main()
