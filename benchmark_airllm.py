import time
import json
import os
from airllm import AutoModel
import torch

def measure_airllm(prompt, model_path):
    print("Loading model via AirLLM...")
    # AirLLM ожидает путь к директории с весами HF (config.json, safetensors)
    model = AutoModel.from_pretrained(model_path)

    print("Measuring AirLLM...")
    start_time = time.time()

    # Токенизация
    input_tokens = model.tokenizer(prompt, return_tensors="pt")

    # Генерация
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

    # Путь к ПАПКЕ с весами HuggingFace (не GGUF!)
    model_path = input("Enter the path to the HuggingFace model weights folder: ").strip()

    if os.path.exists(model_path):
        try:
            results["AirLLM_Time_Seconds"] = measure_airllm(full_prompt, model_path)
            print(f"AirLLM generation took {results['AirLLM_Time_Seconds']:.2f} seconds.")
        except Exception as e:
            results["AirLLM_Error"] = str(e)
            print(f"Error: {e}")
    else:
        results["AirLLM_Error"] = f"Model path {model_path} not found."
        print(f"Model path {model_path} not found.")

    # Save results
    with open("benchmark_airllm_results.json", "w") as f:
        json.dump(results, f, indent=4)
    print("Results saved to benchmark_airllm_results.json")

if __name__ == "__main__":
    main()
