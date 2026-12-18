"""Perfil de la máquina para la sección 1 del video.

Uso (en el entorno virtual del proyecto):
    pip install openvino psutil
    python scripts/perfil_maquina.py
"""
import platform
import subprocess

import psutil

try:
    import openvino as ov
except ImportError:
    ov = None

GB = 2 ** 30
mem = psutil.virtual_memory()
disco = psutil.disk_usage("C:\\" if platform.system() == "Windows" else "/")

print("=== Perfil de máquina · Vigía Térmico local U5 ===")
print(f"Sistema operativo : {platform.system()} {platform.release()} (build {platform.version()})")
print(f"Procesador        : {platform.processor()}")
print(f"Núcleos / hilos   : {psutil.cpu_count(logical=False)} / {psutil.cpu_count(logical=True)}")
print(f"RAM total / libre : {mem.total / GB:.1f} GB / {mem.available / GB:.1f} GB ({mem.percent:.0f} % en uso)")
print(f"Disco C: libre    : {disco.free / GB:.0f} GB")

if platform.system() == "Windows":
    try:
        salida = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name"],
            capture_output=True, text=True, timeout=20).stdout.strip()
        print("Tarjetas gráficas :", " | ".join(l.strip() for l in salida.splitlines() if l.strip()))
    except Exception as e:  # no es crítico
        print("Tarjetas gráficas : no se pudo consultar", e)

if ov is None:
    print("OpenVINO          : no instalado (pip install openvino)")
else:
    core = ov.Core()
    print(f"OpenVINO          : {ov.get_version()}")
    print(f"Dispositivos OV   : {core.available_devices}")
    for d in core.available_devices:
        print(f"  {d}: {core.get_property(d, 'FULL_DEVICE_NAME')}")
    print("Capacidades CPU   :", core.get_property("CPU", "OPTIMIZATION_CAPABILITIES"))
    print("Nota: Intel solo valida GPU/NPU de Intel. Si aparece una GPU NVIDIA o AMD (vía OpenCL), el proyecto"
          " no la usa: el dispositivo declarado es target_device=CPU.")
