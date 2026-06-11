# Modulo de Etiquetas

Primera pieza del sistema modular. Este modulo se enfoca en generar etiquetas ZPL con codigo QR para tela y ubicaciones BIN.

## Flujo

1. Crear una etiqueta manual con:
   - Numero de parte
   - Cantidad en YARDAS
   - BIN
2. Importar etiquetas desde CSV o Excel. Para el archivo `-REVISION OH BINS TELA.xlsx`, el mapeo natural es:
   - `Part`
   - `On Hand`
   - `Bin`
3. Revisar el lote, descargar ZPL/CSV o enviar a una impresora por red.

## Datos dentro del QR

El QR guarda la informacion como valores separados por coma:

```text
Part,Quantity,Bin
```

Ejemplo:

```text
F01144,315.27,T000-01
```

## Menu de modulos

La pantalla inicial incluye tres accesos grandes:

- Creacion de etiquetas: modulo activo.
- Almacen: visible como espacio reservado para conteo ciclico y control por BIN.
- Yardeo: visible como espacio reservado, sin reglas de negocio todavia.

Los iconos y logos salen de la carpeta `assets`.

## Ejecutar

```powershell
streamlit run app.py
```

## Archivos

- `app.py`: interfaz del modulo en Streamlit.
- `label_core.py`: reglas de negocio, lectura de archivos, generacion ZPL/QR e impresion por socket.
- `styles.py`: estilos visuales de la aplicacion.
- `requirements.txt`: dependencias.
- `sample_labels.csv`: archivo de prueba para validar importacion.

## Vista previa QR

La pantalla muestra un QR real antes de imprimir. Ese QR usa el mismo contenido que se envia a la impresora en ZPL.
