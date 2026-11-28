import os
import torch
import gguf

def test_qwen_image_gpu():
    model_path = r"F:/gemma/Новая папка (2)/qwen-image-2.1-UC-Q8_0.gguf"
    if not os.path.exists(model_path):
        print(f"Error: Model file not found at {model_path}")
        return

    print(f"Loading GGUF reader for {model_path}...")
    reader = gguf.GGUFReader(model_path)
    print(f"Total tensors: {len(reader.tensors)}")

    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    if device.type != "cuda":
        raise RuntimeError("FATAL: CUDA GPU is not available! CPU execution is forbidden.")

    print(f"Target device: {device} ({torch.cuda.get_device_name(0)})")

    # Load tensors to GPU memory
    loaded_count = 0
    total_bytes = 0

    print("Transferring model tensors to GPU (VRAM)...")
    for tensor in reader.tensors:
        # tensor data can be converted/wrapped in torch tensor and moved to CUDA
        data = tensor.data
        if data is not None:
            # torch from numpy/memoryview
            t_tensor = torch.from_numpy(data).to(device)
            loaded_count += 1
            total_bytes += t_tensor.nelement() * t_tensor.element_size()

    allocated_gb = torch.cuda.memory_allocated() / (1024**3)
    print(f"Successfully loaded {loaded_count} tensors to GPU.")
    print(f"Total tensor size: {total_bytes / (1024**3):.2f} GB")
    print(f"PyTorch CUDA memory allocated: {allocated_gb:.2f} GB")

    if allocated_gb > 11.0:
        print("WARNING: Allocated memory exceeds GTX 1080 Ti 11GB VRAM limit!")
    else:
        print("SUCCESS: Model fits entirely within GPU VRAM! Zero CPU offloading.")

if __name__ == "__main__":
    test_qwen_image_gpu()
