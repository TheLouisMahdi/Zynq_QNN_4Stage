@echo off
setlocal EnableExtensions

rem Build DATA PROVIDER as a DLL (or Python .pyd extension).
rem
rem Usage:
rem   build_data_provider_dll.bat
rem   build_data_provider_dll.bat "D:\path\to\DATA PROVIDER"
rem   build_data_provider_dll.bat "D:\path\to\DATA PROVIDER" Debug x64
rem
rem Arguments:
rem   1: source directory (optional when DATA PROVIDER is next to this file)
rem   2: configuration: Release or Debug (default: Release)
rem   3: architecture for a new CMake build: x64 or Win32 (default: x64)

set "SCRIPT_DIR=%~dp0"
set "SOURCE_DIR=%~1"
set "CONFIG=%~2"
set "ARCH=%~3"

if not defined CONFIG set "CONFIG=Release"
if not defined ARCH set "ARCH=x64"

if not defined SOURCE_DIR (
    if exist "%SCRIPT_DIR%DATA PROVIDER\" set "SOURCE_DIR=%SCRIPT_DIR%DATA PROVIDER"
)
if not defined SOURCE_DIR (
    if exist "%SCRIPT_DIR%DATA_PROVIDER\" set "SOURCE_DIR=%SCRIPT_DIR%DATA_PROVIDER"
)
if not defined SOURCE_DIR (
    if exist "%SCRIPT_DIR%CMakeLists.txt" set "SOURCE_DIR=%SCRIPT_DIR%"
)

if not defined SOURCE_DIR (
    echo [ERROR] DATA PROVIDER directory was not found next to this BAT file.
    echo         Pass its path as the first argument, for example:
    echo         "%~f0" "D:\path\to\DATA PROVIDER"
    exit /b 2
)

for %%I in ("%SOURCE_DIR%") do set "SOURCE_DIR=%%~fI"

if not exist "%SOURCE_DIR%\" (
    echo [ERROR] Source directory does not exist:
    echo         %SOURCE_DIR%
    exit /b 3
)

echo [INFO] Source        : %SOURCE_DIR%
echo [INFO] Configuration : %CONFIG%
echo [INFO] Architecture  : %ARCH%

if exist "%SOURCE_DIR%\CMakeLists.txt" goto :build_cmake
if exist "%SOURCE_DIR%\setup.py" goto :build_python

set "DOTNET_PROJECT="
for %%F in ("%SOURCE_DIR%\*.sln") do if exist "%%~fF" if not defined DOTNET_PROJECT set "DOTNET_PROJECT=%%~fF"
if not defined DOTNET_PROJECT (
    for %%F in ("%SOURCE_DIR%\*.csproj") do if exist "%%~fF" if not defined DOTNET_PROJECT set "DOTNET_PROJECT=%%~fF"
)
if defined DOTNET_PROJECT goto :build_dotnet

echo [ERROR] No supported build definition was found.
echo         Expected one of: CMakeLists.txt, setup.py, *.sln, or *.csproj
exit /b 4

:build_cmake
where cmake.exe >nul 2>nul
if errorlevel 1 (
    echo [ERROR] CMake is not installed or is not available in PATH.
    exit /b 10
)

set "BUILD_DIR=%SOURCE_DIR%\build"
echo [INFO] Configuring CMake project...
if exist "%BUILD_DIR%\CMakeCache.txt" (
    cmake -S "%SOURCE_DIR%" -B "%BUILD_DIR%"
) else (
    cmake -S "%SOURCE_DIR%" -B "%BUILD_DIR%" -A "%ARCH%"
)
if errorlevel 1 goto :build_failed

echo [INFO] Building CMake project...
cmake --build "%BUILD_DIR%" --config "%CONFIG%" --parallel
if errorlevel 1 goto :build_failed
goto :show_native_outputs

:build_dotnet
where dotnet.exe >nul 2>nul
if errorlevel 1 (
    echo [ERROR] The dotnet SDK is not installed or is not available in PATH.
    exit /b 11
)

echo [INFO] Building .NET project:
echo        %DOTNET_PROJECT%
dotnet build "%DOTNET_PROJECT%" --configuration "%CONFIG%"
if errorlevel 1 goto :build_failed

echo [SUCCESS] Build completed. DLL files:
for /r "%SOURCE_DIR%\bin\%CONFIG%" %%F in (*.dll) do echo         %%~fF
exit /b 0

:build_python
where python.exe >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python is not installed or is not available in PATH.
    exit /b 12
)

echo [INFO] Building Python extension module (.pyd)...
pushd "%SOURCE_DIR%"
python setup.py build_ext --inplace
set "BUILD_RESULT=%ERRORLEVEL%"
popd
if not "%BUILD_RESULT%"=="0" goto :build_failed

echo [SUCCESS] Build completed. Python extension files:
for /r "%SOURCE_DIR%" %%F in (*.pyd) do echo         %%~fF
exit /b 0

:show_native_outputs
echo [SUCCESS] Build completed. DLL files:
set "DLL_FOUND="
for /r "%BUILD_DIR%" %%F in (*.dll) do (
    echo         %%~fF
    set "DLL_FOUND=1"
)
if not defined DLL_FOUND (
    echo [WARNING] The build succeeded, but no DLL was found under:
    echo           %BUILD_DIR%
    echo           Verify that CMake uses add_library^(... SHARED ...^).
)
exit /b 0

:build_failed
echo [ERROR] Build failed. Review the compiler output above.
exit /b 20
