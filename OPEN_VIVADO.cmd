@echo off
set "PROJECT_VIVADO=C:\Xilinx\Vivado\2023.2\bin\vivado.bat"
if not exist "%PROJECT_VIVADO%" (
  echo Vivado 2023.2 was not found at C:\Xilinx\Vivado\2023.2.
  echo Use Open Project and select artifacts\fpga\generated\system_p8_idx32\vivado_project\zqnn_pl.xpr
  pause
  exit /b 1
)
call "%PROJECT_VIVADO%" -mode gui -source "%~dp0tools\open_vivado_project.tcl"
