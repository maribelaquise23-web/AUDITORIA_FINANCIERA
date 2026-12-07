# Auditoría Financiera (Streamlit)

Aplicación didáctica y de apoyo para planificar, ejecutar y documentar una auditoría de estados financieros según las NIA.

## Módulos
1. Encargo y planificación (NIA 210/300)
2. Carga de estados financieros (CSV/XLSX o manual)
3. Análisis horizontal y vertical
4. Ratios e indicios de empresa en funcionamiento (NIA 570)
5. Materialidad (NIA 320)
6. Matriz de riesgos (NIA 315)
7. Muestreo por unidad monetaria (NIA 530)
8. Asientos de diario (NIA 240) y Ley de Benford
9. Hallazgos, opinión (NIA 450/700/705) y exportación a Word y Excel

## Ejecutar en local
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Publicar en streamlit.app
1. Suba esta carpeta a un repositorio de GitHub.
2. En https://share.streamlit.io elija **Create app** → su repositorio → rama `main` → archivo `app.py`.
3. **Deploy**.

## Pruebas
```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Advertencias
- Es una herramienta de apoyo: la opinión y los juicios son del auditor.
- Los datos viven solo en la sesión; use «Guardar expediente» en la barra lateral.
- No suba datos reales de clientes a un repositorio público ni a una app pública.
- Los porcentajes de materialidad y las escalas de riesgo son referencias, no exigencias de la norma.
