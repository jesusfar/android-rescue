# Herramientas opcionales de rescate

Estas herramientas no reemplazan a `adb + scrcpy`. Sirven como plan B cuando ADB ya esta autorizado, o como recurso de laboratorio si `scrcpy` falla.

## Decision rapida

| Herramienta | Conviene agregar | Motivo |
| --- | --- | --- |
| AndroidScreencast | Si, como plan B manual | Usa ADB y fue pensada para pantallas rotas. Es vieja y requiere Java, pero puede servir si `scrcpy` falla. |
| Adb-Remote-Screen | Solo como referencia | Tambien depende de ADB/Java. Puede ayudar con taps/swipes, pero no aporta mucho si `scrcpy` funciona. |
| adb-control | Solo emergencia | Control basico por ADB. Util para mandar eventos, pero lento y limitado. La app actual ya cubre parte de esto con `input keyevent` y `input text`. |
| droidVNC-NG | No para el primer rescate | Requiere instalar una app y conceder permisos de captura/accesibilidad. No sirve bien si la pantalla esta totalmente negra y no se puede autorizar nada. |

## Recomendacion para este proyecto

1. Mantener `scrcpy` como herramienta principal.
2. Mantener ADB directo en la app para teclas, texto y backup.
3. Agregar AndroidScreencast solo si conseguimos un `.jar` confiable y tenemos Java instalado.
4. No depender de droidVNC-NG para el primer acceso al telefono.

## Donde colocarlas si se prueban

- AndroidScreencast: `tools\androidscreencast\androidscreencast.jar`
- Adb-Remote-Screen: `tools\adb-remote-screen\`
- adb-control: `tools\adb-control\`
- droidVNC-NG: guardar el APK en `tools\droidvnc-ng\`, pero instalarlo solo cuando ya se pueda controlar la pantalla.

## Criterio de uso

Si la app muestra `Listo`, primero usar `Abrir scrcpy`. Si `scrcpy` falla, probar AndroidScreencast. Si ninguna herramienta ve el telefono pero ADB esta autorizado, usar los botones de teclas y backup de la app.

