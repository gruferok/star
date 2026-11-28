
import time
import requests
import json

# Setup for 128k context test
# Using a simple prompt to fill context
context_prompt = "repeat the following sentence one thousand times: " + "This is a test to fill context. " * 500
query = "What is the capital of France?"

def measure_ollama():
    start_time = time.time()
    response = requests.post("http://localhost:11434/api/generate", json={
        "model": "rvn:q8_0",
        "prompt": context_prompt + query,
        "stream": False
    })
    end_time = time.time()
    return end_time - start_time, response.json()['response']

print("Measuring Ollama...")
ollama_time, _ = measure_ollama()
print(f"Ollama time: {ollama_time:.2f} seconds")
