# TaskFlow: gestor de tareas local

Aplicación local con Flask y SQLite para crear, buscar, filtrar, editar,
completar y eliminar tareas.

## Requisitos

- Python 3.10 o posterior y pip.
- Windows con PowerShell (los comandos siguientes son para Windows).

## Instalación y ejecución

Abre PowerShell en la carpeta del proyecto y ejecuta:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Si `python` no está disponible, utiliza `py -3 -m venv .venv` para el primer
comando. Abre <http://127.0.0.1:5000> en el navegador. Para detener el servidor,
pulsa `Ctrl+C` en la terminal. Después de la primera instalación, basta con
ejecutar `.\.venv\Scripts\python.exe app.py` desde la carpeta del proyecto.

## Uso y comprobación

1. Crea una tarea con título, prioridad y, si quieres, descripción y fecha.
2. Busca por título o descripción, sin importar acentos ni mayúsculas, y filtra
   por estado; los filtros se combinan. El resumen cuenta todas las tareas,
   independientemente de los filtros.
3. Usa **Completar** o **Marcar pendiente**, **Editar** y **Eliminar**.
   Al eliminar, confirma la operación o cancélala.
4. Recarga la página o reinicia el servidor: las tareas deben conservarse.
5. Intenta guardar un título vacío o compuesto solo de espacios: no se guardará.

La base de datos se crea automáticamente en `instance\taskflow.sqlite3`.
Conserva ese archivo para respaldar tus tareas. Si se elimina, se perderán.

## Pruebas automáticas

Instala las dependencias con el comando de instalación anterior. Para ejecutar
todas las pruebas, incluidas las existentes de `unittest`, usa:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Las pruebas nuevas de `tests\` usan los fixtures `app` y `client` definidos
en `tests\conftest.py`. Cada prueba recibe una base SQLite independiente en
`tmp_path`; no se usa la base de datos de tareas reales. Las pruebas previas
de `test_app.py` conservan su propio aislamiento con `TemporaryDirectory`.
La suite comprueba creación, persistencia, listado, edición, cambio de estado,
eliminación, validación y renderizado seguro de caracteres especiales.

## Comprobar el diseño adaptable

En el navegador, abre las herramientas de desarrollador con `F12` y activa
la barra de dispositivos con `Ctrl+Shift+M`. Prueba anchos de 360, 480, 768 y
1280 píxeles. Revisa formularios, filtros y tareas con textos largos; abre
**Eliminar** para comprobar la pantalla de confirmación y usa **Cancelar**
para conservar la tarea. No debe aparecer desplazamiento horizontal de página.

## Alcance

Es una aplicación para uso local, sin cuentas ni autenticación. No la expongas
a Internet ni a una red compartida. La clave de sesión cambia al reiniciar el
servidor: si un formulario abierto deja de funcionar, recarga la página.
El servidor incluido es de desarrollo y no está pensado para producción.
