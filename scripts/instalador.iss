; Instalador de Mostrador (Inno Setup): un solo .exe que instala dist\Mostrador,
; crea los iconos y abre el programa.
;
; Se instala para el usuario, sin pedir permisos de administrador, en
; %LOCALAPPDATA%\Programs\Mostrador: el actualizador automatico tiene que poder
; reemplazar app\ y lib\ sin permisos especiales.
;
; Uso (lo corre el workflow despues de armar_paquete.ps1):
;   ISCC.exe /DVersion=1.3 scripts\instalador.iss   ->  dist\Mostrador-Instalador.exe

#ifndef Version
  #define Version "0.0"
#endif

[Setup]
AppId={{6A1B7E2C-4D3F-4E8A-9B1C-5F2D8E7A3C41}
AppName=Mostrador
AppVersion={#Version}
AppVerName=Mostrador {#Version}
AppPublisher=Mostrador
DefaultDirName={userpf}\Mostrador
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Mostrador-Instalador
SetupIconFile=..\recursos\icono.ico
UninstallDisplayIcon={app}\Mostrador.exe
UninstallDisplayName=Mostrador
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
ShowLanguageDialog=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "..\dist\Mostrador\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userdesktop}\Mostrador"; Filename: "{app}\Mostrador.exe"; WorkingDir: "{app}"; Comment: "Gestioná los productos de tu tienda Tiendanube"
Name: "{userprograms}\Mostrador"; Filename: "{app}\Mostrador.exe"; WorkingDir: "{app}"; Comment: "Gestioná los productos de tu tienda Tiendanube"

[Run]
Filename: "{app}\Mostrador.exe"; Description: "Abrir Mostrador"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; lo que dejan las actualizaciones (app.old, lib.new...)
Type: filesandordirs; Name: "{app}"
