@echo off
rem Uso: colmap_sfm.bat <pasta splat>\<cena>   (fotos em <cena>\input)
rem Saida: <cena>\dataset\{images,sparse\0} pronto para o LichtFeld Studio.
rem COLMAP: variavel de ambiente COLMAP_EXE ou colmap no PATH
set C=%COLMAP_EXE%
if "%C%"=="" set C=colmap
set S=%~1
if not exist "%S%\input" (echo falta %S%\input & exit /b 1)
mkdir "%S%\distorted\sparse" 2>nul
"%C%" feature_extractor --database_path "%S%\distorted\db.db" --image_path "%S%\input" --ImageReader.single_camera 1 --ImageReader.camera_model OPENCV || exit /b 2
"%C%" exhaustive_matcher --database_path "%S%\distorted\db.db" || exit /b 3
"%C%" mapper --database_path "%S%\distorted\db.db" --image_path "%S%\input" --output_path "%S%\distorted\sparse" || exit /b 4
"%C%" image_undistorter --image_path "%S%\input" --input_path "%S%\distorted\sparse\0" --output_path "%S%\dataset" --output_type COLMAP --max_image_size 1600 || exit /b 5
rem LichtFeld espera sparse\0
mkdir "%S%\dataset\sparse\0" 2>nul
move /y "%S%\dataset\sparse\*.bin" "%S%\dataset\sparse\0\" >nul
"%C%" model_analyzer --path "%S%\dataset\sparse\0"
echo SFM_OK
