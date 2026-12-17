@echo off
REM Arranca OVMS en la CPU, solo en 127.0.0.1 (sin --rest_bind_address escucharía en 0.0.0.0)
REM Requiere: carpeta ovms\ (descomprimida) y models\qwen2.5-1.5b-int4-ov\
setlocal
set MODELO=models\qwen2.5-1.5b-int4-ov
if not "%1"=="" set MODELO=%1

if not exist ovms\ovms.exe (
  echo No encuentro ovms\ovms.exe. Revisa el paso de instalacion de OVMS en el README.
  exit /b 1
)
if not exist %MODELO%\openvino_model.xml (
  echo No encuentro %MODELO%\openvino_model.xml. Descarga o convierte el modelo primero.
  exit /b 1
)

ovms\ovms.exe --rest_port 8000 --rest_bind_address 127.0.0.1 ^
  --model_path %MODELO% --model_name vigia-qwen ^
  --task text_generation --target_device CPU ^
  --tool_parser hermes3 --cache_size 1
