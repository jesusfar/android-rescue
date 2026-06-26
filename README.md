# Android Rescue Control

Asistente para diagnosticar, visualizar, controlar y rescatar datos de telefonos Android con pantalla rota desde Windows.

## Idea central

Un hub USB comun no convierte automaticamente a la PC en teclado/mouse del telefono. Para controlar Android desde Windows se necesita que el dispositivo aparezca por ADB y que Android haya autorizado esa conexion.

Condiciones posibles:

- Depuracion USB activada y autorizada previamente en esa PC.
- Pantalla/tactil lo bastante funcional para autorizar ADB.
- Alguna app previa ya configurada, como Phone Link, Samsung Flow, Vysor o similar.

La aplicacion se enfoca en la ruta viable: detectar ADB, abrir `scrcpy`, controlar con comandos ADB, usar capturas interactivas y rescatar archivos.

## Requisitos

- Windows 10/11.
- Python 3.10 o superior.
- Android Platform Tools (`adb.exe`) en `tools\platform-tools`.
- `scrcpy.exe` en `tools\scrcpy`.

## Uso

```powershell
python app.py
```

O doble clic en:

```text
run.bat
```

## Funciones principales

- Diagnostico guiado de ADB, dispositivo, drivers y estado USB.
- Apertura de `scrcpy` para control remoto completo cuando ADB esta autorizado.
- Control por ADB: teclas, texto, PIN + Enter, taps y swipes.
- Visor de capturas: captura pantalla, permite click para tap y arrastre para swipe.
- Auto-captura cada 2 segundos.
- Backup rapido de carpetas comunes: DCIM, Pictures, Download, Documents, Movies, Music y WhatsApp Media.
- Reporte tecnico con modelo, Android, bateria, almacenamiento, herramientas y dispositivos USB vistos por Windows.
- Plan B con AndroidScreencast si existe el `.jar` y Java esta instalado.
- Soporte para Android antiguo: detecta el nivel de API, bloquea `scrcpy` por debajo de Android 5.0 (API 21) con aviso claro y captura pantalla con metodo alternativo (`screencap` + `pull`) cuando `exec-out` no existe.
- Pestaña **Sin depuracion** para telefonos donde nunca se activo la depuracion USB: deteccion de dispositivos MTP/USB y unidades extraibles sin ADB, guia de raton por OTG, enlaces a herramientas del fabricante y deteccion de recovery/fastboot.

## Telefonos antiguos o sin depuracion USB

- **Android antiguo (< 5.0):** la app sigue funcionando para captura y backup por ADB; `scrcpy` queda deshabilitado automaticamente y se recomienda el visor por capturas o AndroidScreencast.
- **Depuracion USB nunca activada:** ADB no puede ver el telefono y **no se puede activar a distancia**. Usa la pestaña `Sin depuracion` en este orden:
  1. **MTP / Almacenamiento:** si el telefono se puede desbloquear, aparece en el Explorador como dispositivo portatil y se copian las carpetas sin ADB.
  2. **Raton por OTG:** un adaptador USB-OTG + mouse permite controlar la pantalla rota para desbloquear y activar la depuracion USB.
  3. **Herramientas del fabricante / recovery-fastboot** como ultimo recurso.

## Estados posibles

- `Listo`: ADB detecta el telefono y esta autorizado.
- `No autorizado`: el telefono esta conectado, pero Android pide confirmar la huella RSA en pantalla.
- `Offline`: ADB ve el dispositivo, pero no puede comunicarse bien.
- `Sin dispositivo`: Windows/ADB no detecta el telefono.
- `Falta ADB`: no se encontro `adb.exe`.

## Herramientas opcionales

La herramienta principal sigue siendo `scrcpy`. Tambien se evaluaron AndroidScreencast, Adb-Remote-Screen, adb-control y droidVNC-NG.

Resumen:

- AndroidScreencast: conviene como plan B manual si ADB ya esta autorizado y Java esta instalado.
- Adb-Remote-Screen: solo como referencia secundaria; no aporta mucho si `scrcpy` funciona.
- adb-control: solo emergencia; la app ya cubre teclas/texto/tap/swipe por ADB.
- droidVNC-NG: no conviene para el primer rescate porque requiere instalar app y conceder permisos.

Detalle completo: `docs\herramientas-opcionales.md`.

## Limitacion importante

El programa no desbloquea telefonos ni salta permisos de Android. Si ADB nunca fue autorizado, hay que conseguir alguna forma fisica de ver/tocar la pantalla, aunque sea parcialmente, para aceptar el permiso.
