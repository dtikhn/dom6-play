@echo off
rem Launch Dominions 6 with the repo's vanilla corpus as the save directory.
set DOM6_SAVE=%~dp0..\corpus\vanilla_save
start "" "C:\Program Files (x86)\Steam\steamapps\common\Dominions6\Dominions6.exe" --nosteam
