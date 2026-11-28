import os
import sys
import gc
import time
import argparse
import torch
from PIL import Image

# ==============================================================================
# НАСТРОЙКИ ПО УМОЛЧАНИЮ / DEFAULT CONFIGURATION
# ==============================================================================
DEFAULT_PROMPT = ""
DEFAULT_GGUF_PATH = r"F:\gemma\Новая папка (2)\qwen-image-2.1-UC-Q8_0.gguf"
DEFAULT_WIDTH = 1024
DEFAULT_HEIGHT = 1024
DEFAULT_STEPS = 100
DEFAULT_CFG = 1.0  # Для Qwen 2.1 рекомендуется 1.0
DEFAULT_SEED = 42
DEFAULT_OUTPUT = "qwen_image_result.png"
# ==============================================================================

def parse_args():
    parser = argparse.ArgumentParser(description="Qwen-Image 2.1 GGUF GPU Image Generator (GTX 1080 Ti)")
    parser.add_argument("--prompt", type=str, default=DEFAULT_PROMPT, help="Текстовый промпт")
    parser.add_argument("--image", type=str, default=None, help="Путь к входному изображению (для Image-to-Image)")
    parser.add_argument("--gguf", type=str, default=DEFAULT_GGUF_PATH, help="Путь к GGUF файлу модели")
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH, help="Ширина изображения (1024)")
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT, help="Высота изображения (1024)")
    parser.add_argument("--steps", type=int, default=DEFAULT_STEPS, help="Количество шагов инференса")
    parser.add_argument("--cfg", type=float, default=DEFAULT_CFG, help="CFG масштаб (по умолчанию 1.0)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Случайное зерно (seed)")
    parser.add_argument("--output", type=str, default=DEFAULT_OUTPUT, help="Имя выходного файла")
    return parser.parse_args()

def print_vram(stage_name: str, device: torch.device):
    allocated = torch.cuda.memory_allocated(device) / (1024 ** 3)
    reserved = torch.cuda.memory_reserved(device) / (1024 ** 3)
    print(f"[{stage_name}] VRAM: {allocated:.2f} GB (занято) / {reserved:.2f} GB (выделено)")

def main():
    args = parse_args()

    print("=" * 75)
    print(" Qwen-Image 2.1 (GGUF Q8_0) - 100% GPU Inference (GTX 1080 Ti)")
    print("=" * 75)

    if not torch.cuda.is_available():
        print("[ОШИБКА] CUDA GPU недоступна в системе!")
        sys.exit(1)

    device = torch.device("cuda")
    gpu_name = torch.cuda.get_device_name(0)
    total_vram = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
    print(f"GPU: {gpu_name} ({total_vram:.2f} GB VRAM)")

    if not os.path.exists(args.gguf):
        print(f"[ОШИБКА] Файл GGUF модели не найден: {args.gguf}")
        sys.exit(1)

    from diffusers import (
        QwenImage21Pipeline,
        QwenImage21Transformer2DModel,
        AutoencoderKLQwenImage21,
        FlowMatchEulerDiscreteScheduler,
        GGUFQuantizationConfig
    )
    import diffusers.quantizers.gguf.utils as gguf_utils
    from diffusers.pipelines.qwenimage21.pipeline_qwenimage21 import calculate_dimensions
    from transformers import BitsAndBytesConfig, Qwen3VLForConditionalGeneration, Qwen3VLProcessor

    # --------------------------------------------------------------------------
    # ЭТАП 1: Кодирование промпта (Qwen3-VL в 4-бит на GPU)
    # --------------------------------------------------------------------------
    print("\n[1/4] Загрузка Text Encoder (Qwen3-VL 4-bit NF4) и кодирование промпта...")
    processor = Qwen3VLProcessor.from_pretrained(
        "Qwen/Qwen-Image-2.1",
        subfolder="processor",
        local_files_only=True
    )
    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_quant_type="nf4"
    )
    text_encoder = Qwen3VLForConditionalGeneration.from_pretrained(
        "Qwen/Qwen-Image-2.1",
        subfolder="text_encoder",
        quantization_config=bnb_config,
        torch_dtype=torch.float16,
        device_map={"": 0},
        local_files_only=True
    )

    scheduler = FlowMatchEulerDiscreteScheduler.from_pretrained(
        "Qwen/Qwen-Image-2.1",
        subfolder="scheduler",
        local_files_only=True
    )
    vae = AutoencoderKLQwenImage21.from_pretrained(
        "Qwen/Qwen-Image-2.1",
        subfolder="vae",
        torch_dtype=torch.float16,
        local_files_only=True
    )

    temp_pipe = QwenImage21Pipeline(
        scheduler=scheduler,
        vae=vae,
        text_encoder=text_encoder,
        processor=processor,
        transformer=None
    )

    input_images = None
    if args.image:
        if not os.path.exists(args.image):
            print(f"[ОШИБКА] Входной файл изображения не найден: {args.image}")
            sys.exit(1)
        raw_img = Image.open(args.image).convert("RGBA")
        output_res = max(args.width, args.height)
        in_w, in_h, _ = calculate_dimensions(output_res * output_res, raw_img.size[0] / raw_img.size[1])
        input_images = [temp_pipe.image_processor.resize(raw_img, width=in_w, height=in_h)]
        print(f"[INFO] Входное изображение загружено: {args.image} ({raw_img.size[0]}x{raw_img.size[1]} -> {in_w}x{in_h})")

    with torch.inference_mode():
        prompt_embeds, prompt_embeds_mask, image_pad_mask = temp_pipe.encode_prompt(
            prompt=args.prompt,
            image=input_images,
            device=device
        )

    print(f"Промпт закодирован: shape={prompt_embeds.shape}")

    # Выгружаем Text Encoder для освобождения VRAM под DiT Transformer
    temp_pipe.text_encoder = None
    del text_encoder
    del temp_pipe
    gc.collect()
    torch.cuda.empty_cache()
    print_vram("После выгрузки Text Encoder", device)

    # --------------------------------------------------------------------------
    # ЭТАП 2: Загрузка GGUF DiT Transformer и исправление бага diffusers
    # --------------------------------------------------------------------------
    print(f"\n[2/4] Загрузка GGUF DiT Transformer ({os.path.basename(args.gguf)})...")
    transformer = QwenImage21Transformer2DModel.from_single_file(
        args.gguf,
        quantization_config=GGUFQuantizationConfig(compute_dtype=torch.float16),
        torch_dtype=torch.float16,
    )

    # Исправление бага diffusers: нелинейные параметры (RMSNorm) загружаются
    # как сырые uint8 GGUFParameter вместо dequantized float16.
    fixed_count = 0
    for name, module in transformer.named_modules():
        for p_name, param in module.named_parameters(recurse=False):
            if isinstance(param, gguf_utils.GGUFParameter) and not isinstance(module, gguf_utils.GGUFLinear):
                deq = gguf_utils.dequantize_gguf_tensor(param).to(torch.float16)
                setattr(module, p_name, torch.nn.Parameter(deq, requires_grad=False))
                fixed_count += 1
    print(f"Исправлено {fixed_count} параметров RMSNorm слоев.")

    # --------------------------------------------------------------------------
    # ЭТАП 3: Сборка рабочего пайплайна на GPU
    # --------------------------------------------------------------------------
    print("\n[3/4] Сборка пайплайна полностью на GPU (100% VRAM execution)...")
    pipe = QwenImage21Pipeline(
        scheduler=scheduler,
        vae=vae,
        text_encoder=None,
        processor=processor,
        transformer=transformer
    )

    pipe = pipe.to(device)
    print_vram("Пайплайн на GPU готов", device)

    # Прокидываем image_pad_mask в encode_prompt пайплайна
    orig_encode_prompt = pipe.encode_prompt
    def patched_encode_prompt(*p_args, **p_kwargs):
        if p_kwargs.get("prompt_embeds") is not None and image_pad_mask is not None:
            p_kwargs["image_pad_mask"] = image_pad_mask
        return orig_encode_prompt(*p_args, **p_kwargs)
    pipe.encode_prompt = patched_encode_prompt

    # --------------------------------------------------------------------------
    # ЭТАП 4: Генерация изображения
    # --------------------------------------------------------------------------
    print("\n" + "=" * 75)
    print(" ПАРАМЕТРЫ ГЕНЕРАЦИИ:")
    print(f" - Промпт: \"{args.prompt}\"")
    if args.image:
        print(f" - Входное изображение: \"{args.image}\"")
    print(f" - Разрешение: {args.width}x{args.height}")
    print(f" - Шагов диффузии: {args.steps}")
    print(f" - CFG scale: {args.cfg}")
    print(f" - Seed: {args.seed}")
    print("=" * 75 + "\n")

    generator = torch.Generator(device=device).manual_seed(args.seed) if args.seed is not None else None
    start_time = time.time()

    with torch.inference_mode():
        image = pipe(
            prompt_embeds=prompt_embeds,
            prompt_embeds_mask=prompt_embeds_mask,
            image=input_images,
            height=args.height,
            width=args.width,
            num_inference_steps=args.steps,
            true_cfg_scale=args.cfg,
            generator=generator,
            output_type="pil"
        ).images[0]

    elapsed = time.time() - start_time
    output_path = os.path.abspath(args.output)
    image.save(output_path)

    print("-" * 75)
    print(f" [УСПЕХ] Изображение успешно сгенерировано за {elapsed:.2f} сек!")
    print(f" [ФАЙЛ]  {output_path}")
    print("-" * 75)

if __name__ == "__main__":
    main()
