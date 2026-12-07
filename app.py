"""Auditoría Financiera — aplicación Streamlit."""
from datetime import date

import pandas as pd
import streamlit as st

from auditoria import analisis, asientos, datos, expediente, informe, materialidad, muestreo, riesgos

st.set_page_config(page_title="Auditoría Financiera", page_icon="📊", layout="wide")


# ---------- Estado de la sesión ----------
def iniciar():
    st.session_state.setdefault("campos", {})
    st.session_state.setdefault("tablas", {})
    st.session_state.setdefault("version", 0)


def reemplazar(campos, tablas):
    st.session_state.campos = campos
    st.session_state.tablas = tablas
    st.session_state.version += 1  # reinicia los controles


def campo(control, nombre, etiqueta, defecto, **opciones):
    """Control cuyo valor se conserva al cambiar de módulo."""
    clave = f"w{st.session_state.version}_{nombre}"
    if clave not in st.session_state:
        valor = st.session_state.campos.get(nombre, defecto)
        if isinstance(defecto, date) and isinstance(valor, str):
            valor = date.fromisoformat(valor)
        st.session_state[clave] = valor
    valor = control(etiqueta, key=clave, **opciones)
    st.session_state.campos[nombre] = valor.isoformat() if isinstance(valor, date) else valor
    return valor


def guardar_tabla(nombre, df):
    st.session_state.tablas[nombre] = df.reset_index(drop=True)
    st.session_state.version += 1


def tabla(nombre):
    return st.session_state.tablas.get(nombre)


class FaltanDatos(Exception):
    pass


def requerir_estados():
    df = tabla("estados")
    if df is None:
        raise FaltanDatos("Primero cargue los estados financieros en el módulo 2.")
    return df


def materialidad_vigente():
    """Recalcula la materialidad con las cifras actuales; None si aún no se definió."""
    c = st.session_state.campos
    previa = c.get("materialidad_calc")
    if not previa or tabla("estados") is None:
        return None
    try:
        vigente = materialidad.calcular(tabla("estados"), previa["base"], previa["porcentaje"],
                                        c.get("pct_ejecucion", 75), c.get("pct_trivial", 5))
    except (ValueError, KeyError):
        return None
    c["materialidad_calc"] = vigente
    return vigente


def dinero(valor):
    return f"{st.session_state.campos.get('moneda', 'S/')} {valor:,.2f}"


def csv(df):
    return df.to_csv(index=False).encode("utf-8-sig")


def importador(nombre, preparar, ejemplo, columnas):
    """Carga una tabla desde archivo o con datos de ejemplo."""
    with st.expander("Cargar datos", expanded=tabla(nombre) is None):
        st.caption("Columnas esperadas: " + ", ".join(columnas))
        st.download_button("Descargar plantilla CSV", csv(ejemplo()), f"plantilla_{nombre}.csv", "text/csv",
                           key=f"plantilla_{nombre}")
        archivo = st.file_uploader("Archivo CSV o XLSX", type=["csv", "xlsx"],
                                   key=f"archivo_{nombre}_{st.session_state.version}")
        c1, c2 = st.columns(2)
        importar = c1.button("Importar archivo", disabled=archivo is None, key=f"importar_{nombre}")
        demo = c2.button("Usar datos de ejemplo", key=f"demo_{nombre}")
        if importar or demo:
            try:
                nuevo = ejemplo() if demo else preparar(datos.leer_archivo(archivo))
            except datos.ErrorDatos as exc:
                st.error(str(exc))
                return
            if nombre == "poblacion":
                st.session_state.tablas.pop("muestra", None)
                st.session_state.campos.pop("muestra_meta", None)
                st.session_state.campos.pop("muestra_revisada", None)
            guardar_tabla(nombre, nuevo)
            st.rerun()


# ---------- Módulos ----------
def mod_encargo():
    st.header("1. Datos del encargo y planificación")
    c1, c2 = st.columns(2)
    with c1:
        campo(st.text_input, "entidad", "Entidad auditada", "")
        campo(st.text_input, "ruc", "RUC / identificación", "")
        campo(st.text_input, "auditor", "Auditor o firma responsable", "")
        campo(st.selectbox, "moneda", "Moneda", "S/", options=["S/", "US$", "€"])
    with c2:
        campo(st.date_input, "cierre", "Fecha de cierre auditada", date(date.today().year - 1, 12, 31))
        campo(st.selectbox, "marco", "Marco de información financiera", "las NIIF",
              options=["las NIIF", "las NIIF para las PYMES", "el marco contable aplicable"])
        campo(st.text_area, "objetivo", "Objetivo y alcance",
              "Expresar una opinión sobre la razonabilidad de los estados financieros.")
    st.subheader("Lista de verificación de planificación")
    for i, tarea in enumerate([
            "Aceptación y continuidad del cliente evaluadas",
            "Carta de encargo firmada (NIA 210)",
            "Independencia del equipo confirmada",
            "Conocimiento de la entidad y su control interno (NIA 315)",
            "Discusión del equipo sobre riesgo de fraude (NIA 240)",
            "Estrategia y plan de auditoría documentados (NIA 300)"]):
        campo(st.checkbox, f"check_{i}", tarea, False)
    hechas = sum(bool(st.session_state.campos.get(f"check_{i}")) for i in range(6))
    st.progress(hechas / 6, text=f"{hechas} de 6 completadas")


def mod_estados():
    st.header("2. Estados financieros")
    st.write("Registre gastos, activos y pasivos en positivo. Los resultados acumulados incluyen "
             "el resultado del ejercicio.")
    importador("estados", lambda d: datos.preparar_estados(d)[0], datos.ejemplo_estados, datos.COLUMNAS_EF)
    df = tabla("estados")
    if df is None:
        if st.button("Ingresar cifras manualmente"):
            vacio = pd.DataFrame({"rubro": list(datos.CATALOGO), "anterior": 0.0, "actual": 0.0})
            guardar_tabla("estados", datos.preparar_estados(vacio)[0])
            st.rerun()
        return
    with st.form("form_estados"):
        editado = st.data_editor(
            df, hide_index=True, disabled=["rubro", "descripcion"],
            key=f"ed_estados_{st.session_state.version}",
            column_config={c: st.column_config.NumberColumn(c.capitalize(), format="%.2f")
                           for c in ("anterior", "actual")})
        if st.form_submit_button("Guardar cambios"):
            guardar_tabla("estados", datos.preparar_estados(editado)[0])
            st.rerun()
    for col, nombre in (("anterior", "Año anterior"), ("actual", "Año actual")):
        t = analisis.totales(df, col)
        dif = analisis.descuadre(df, col)
        st.subheader(nombre)
        a, b, c, d = st.columns(4)
        a.metric("Activo total", dinero(t["activo_total"]))
        b.metric("Pasivo total", dinero(t["pasivo_total"]))
        c.metric("Patrimonio", dinero(t["patrimonio"]))
        d.metric("Utilidad neta", dinero(t["utilidad_neta"]))
        if abs(dif) > 0.5:
            st.error(f"El estado no cuadra: Activo − Pasivo − Patrimonio = {dinero(dif)}")
        else:
            st.success("La ecuación contable cuadra.")


def mod_analisis():
    st.header("3. Análisis horizontal y vertical")
    df = requerir_estados()
    mat = materialidad_vigente()
    if mat:
        st.caption(f"Materialidad de ejecución vigente: {dinero(mat['ejecucion'])}")
    c1, c2 = st.columns(2)
    with c1:
        importe = campo(st.number_input, "umbral_importe", "Variación mínima a investigar (importe)",
                        float(mat["ejecucion"]) if mat else 0.0, min_value=0.0, step=1000.0)
    with c2:
        pct = campo(st.number_input, "umbral_pct", "Variación mínima a investigar (%)", 10.0,
                    min_value=0.0, step=1.0)
    h, v = st.tabs(["Horizontal", "Vertical"])
    with h:
        res = analisis.horizontal(df, importe, pct)
        st.dataframe(res.round(2), hide_index=True)
        marcadas = res[res["investigar"]]
        st.warning(f"{len(marcadas)} partidas requieren explicación.")
        st.bar_chart(res.set_index("descripcion")["variacion"], horizontal=True)
    with v:
        st.caption("Base: activo total (situación financiera) y ventas (resultados).")
        st.dataframe(analisis.vertical(df).round(2), hide_index=True)


def mod_ratios():
    st.header("4. Ratios financieros")
    df = requerir_estados()
    st.caption("Calculados con saldos de cierre. «None» o vacío: no se puede calcular.")
    res = analisis.ratios(df)
    for grupo, parte in res.groupby("grupo", sort=False):
        st.subheader(grupo)
        st.dataframe(parte.drop(columns="grupo").round(2), hide_index=True)
    st.subheader("Indicios sobre empresa en funcionamiento (NIA 570)")
    alertas = analisis.alertas_continuidad(df)
    for alerta in alertas:
        st.warning(alerta)
    if not alertas:
        st.success("No se detectaron los indicios financieros evaluados. Considere también factores no financieros.")


def mod_materialidad():
    st.header("5. Materialidad (NIA 320)")
    df = requerir_estados()
    st.caption("Los rangos son referencias de práctica profesional; la NIA 320 no fija porcentajes.")
    base = campo(st.selectbox, "base", "Base de referencia", "Utilidad antes de impuestos",
                 options=list(materialidad.BASES))
    _, minimo, maximo, sugerido = materialidad.BASES[base]
    st.write(f"Rango orientativo: {minimo} % a {maximo} %")
    pct = campo(st.number_input, f"pct_{base}", "Porcentaje aplicado", sugerido,
                min_value=0.01, max_value=20.0, step=0.25)
    ejec = campo(st.slider, "pct_ejecucion", "Materialidad de ejecución (% de la global)", 75,
                 min_value=50, max_value=90)
    triv = campo(st.slider, "pct_trivial", "Umbral claramente insignificante (% de la global)", 5,
                 min_value=1, max_value=10)
    campo(st.text_area, "justificacion", "Justificación del juicio profesional", "")
    try:
        m = materialidad.calcular(df, base, pct, ejec, triv)
    except ValueError as exc:
        st.session_state.campos.pop("materialidad_calc", None)
        st.error(str(exc))
        return
    st.session_state.campos["materialidad_calc"] = m
    if not minimo <= pct <= maximo:
        st.warning("El porcentaje está fuera del rango orientativo: documente el motivo.")
    a, b, c, d = st.columns(4)
    a.metric("Importe base", dinero(m["importe_base"]))
    b.metric("Materialidad global", dinero(m["global"]))
    c.metric("De ejecución", dinero(m["ejecucion"]))
    d.metric("Insignificante", dinero(m["trivial"]))


def mod_riesgos():
    st.header("6. Matriz de riesgos (NIA 315)")
    if tabla("riesgos") is None:
        c1, c2 = st.columns(2)
        if c1.button("Usar matriz de ejemplo"):
            guardar_tabla("riesgos", riesgos.ejemplo())
            st.rerun()
        if c2.button("Empezar en blanco"):
            guardar_tabla("riesgos", riesgos.ejemplo().iloc[0:0])
            st.rerun()
        return
    cc = st.column_config
    with st.form("form_riesgos"):
        editado = st.data_editor(
            tabla("riesgos"), num_rows="dynamic", hide_index=True,
            key=f"ed_riesgos_{st.session_state.version}",
            column_config={
                "area": cc.TextColumn("Área"),
                "asercion": cc.SelectboxColumn("Aserción", options=riesgos.ASERCIONES),
                "riesgo": cc.TextColumn("Riesgo"),
                "probabilidad": cc.NumberColumn("Probabilidad (1-5)", min_value=1, max_value=5, step=1),
                "impacto": cc.NumberColumn("Impacto (1-5)", min_value=1, max_value=5, step=1),
                "riesgo_control": cc.SelectboxColumn("Riesgo de control", options=list(riesgos.CONTROL)),
                "respuesta": cc.TextColumn("Respuesta del auditor")})
        if st.form_submit_button("Guardar matriz"):
            guardar_tabla("riesgos", editado)
            st.rerun()
    if tabla("riesgos").empty:
        return
    ra = campo(st.slider, "riesgo_auditoria", "Riesgo de auditoría aceptable (%)", 5, min_value=1, max_value=10)
    st.subheader("Evaluación")
    st.caption("Escala didáctica: RI = probabilidad × impacto / 25; RD máximo = RA / (RI × RC).")
    st.dataframe(riesgos.evaluar(tabla("riesgos"), ra / 100), hide_index=True)
    st.subheader("Mapa de riesgo inherente (cantidad de riesgos)")
    st.dataframe(riesgos.mapa_calor(tabla("riesgos")))


def mod_muestreo():
    st.header("7. Muestreo por unidad monetaria (NIA 530)")
    importador("poblacion", datos.preparar_poblacion, datos.ejemplo_poblacion, datos.COLUMNAS_POBLACION)
    pob = tabla("poblacion")
    if pob is None:
        return
    total = float(pob.loc[pob["importe"] > 0, "importe"].sum())
    excluidas = int((pob["importe"] <= 0).sum())
    st.write(f"Población positiva: **{dinero(total)}** en {len(pob) - excluidas} partidas.")
    if excluidas:
        st.warning(f"{excluidas} partidas en cero o negativas quedan fuera: revíselas por separado.")
    mat = materialidad_vigente()
    if mat:
        st.caption(f"Materialidad de ejecución vigente: {dinero(mat['ejecucion'])}")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        conf = campo(st.selectbox, "confianza", "Confianza (%)", 95, options=list(muestreo.FACTORES))
    with c2:
        tolerable = campo(st.number_input, "tolerable", "Error tolerable",
                          float(mat["ejecucion"]) if mat else round(total * 0.05, 2), min_value=0.0, step=1000.0)
    with c3:
        esperado = campo(st.number_input, "esperado", "Error esperado", 0.0, min_value=0.0, step=1000.0)
    with c4:
        semilla = campo(st.number_input, "semilla", "Semilla aleatoria", 2026, min_value=0, step=1)
    try:
        n = muestreo.tamano(total, tolerable, esperado, conf)
    except ValueError as exc:
        st.error(str(exc))
        return
    st.metric("Tamaño de muestra calculado (selecciones)", n)
    if st.button("Generar muestra (reemplaza la anterior)"):
        nueva, intervalo = muestreo.seleccionar(pob, n, int(semilla))
        st.session_state.campos["muestra_meta"] = {
            "intervalo": intervalo, "confianza": conf, "tolerable": tolerable,
            "esperado": esperado, "semilla": int(semilla), "n": n}
        st.session_state.campos.pop("muestra_revisada", None)
        guardar_tabla("muestra", nueva)
        st.rerun()
    meta = st.session_state.campos.get("muestra_meta")
    if tabla("muestra") is None or not meta:
        return
    st.subheader("Muestra seleccionada")
    st.caption(f"Generada con confianza {meta['confianza']} %, error tolerable {dinero(meta['tolerable'])}, "
               f"semilla {meta['semilla']} e intervalo {dinero(meta['intervalo'])}. "
               f"Partidas distintas: {len(tabla('muestra'))}.")
    with st.form("form_muestra"):
        editado = st.data_editor(
            tabla("muestra"), hide_index=True, disabled=["id", "detalle", "importe", "tipo"],
            key=f"ed_muestra_{st.session_state.version}")
        if st.form_submit_button("Guardar valores auditados"):
            guardar_tabla("muestra", editado)
            st.rerun()
    st.download_button("Descargar muestra", csv(tabla("muestra")), "muestra.csv", "text/csv")
    try:
        r = muestreo.evaluar(tabla("muestra"), meta["intervalo"], meta["confianza"])
    except ValueError as exc:
        st.error(str(exc))
        return
    st.subheader("Evaluación de resultados")
    st.caption("Válida solo después de auditar y guardar todas las partidas.")
    a, b, c = st.columns(3)
    a.metric("Diferencias encontradas", r["errores_encontrados"])
    b.metric("Error proyectado", dinero(r["error_proyectado"]))
    c.metric("Límite superior de error", dinero(r["limite_superior"]))
    if r["subestimaciones"]:
        st.warning(f"Subestimaciones observadas (evaluar aparte): {dinero(r['subestimaciones'])}")
    revisada = campo(st.checkbox, "muestra_revisada",
                     "Confirmo que audité todas las partidas", False)
    if revisada:
        if r["limite_superior"] <= meta["tolerable"]:
            st.success("El límite superior no excede el error tolerable.")
        else:
            st.error("El límite superior excede el error tolerable: amplíe las pruebas o proponga ajustes.")


def mod_asientos():
    st.header("8. Asientos de diario (NIA 240) y Ley de Benford")
    importador("asientos", datos.preparar_asientos, datos.ejemplo_asientos, datos.COLUMNAS_ASIENTOS)
    df = tabla("asientos")
    if df is None:
        return
    t1, t2 = st.tabs(["Pruebas de asientos", "Ley de Benford"])
    with t1:
        cierre = st.session_state.campos.get("cierre") or df["fecha"].max().date().isoformat()
        st.caption(f"Fecha de cierre usada: {cierre} (módulo 1).")
        c1, c2, c3 = st.columns(3)
        with c1:
            dias = campo(st.number_input, "dias_cierre", "Días previos al cierre", 5, min_value=1, max_value=60)
        with c2:
            limite = campo(st.number_input, "limite_aprob", "Límite de aprobación", 10000.0,
                           min_value=1.0, step=1000.0)
        with c3:
            multiplo = campo(st.number_input, "multiplo", "Múltiplo de importe redondo", 1000.0,
                             min_value=1.0, step=100.0)
        marcas = asientos.pruebas(df, cierre, dias, limite, multiplo=multiplo)
        st.dataframe(marcas.sum().rename("excepciones").reset_index().rename(columns={"index": "prueba"}),
                     hide_index=True)
        minimo = campo(st.slider, "puntaje_min", "Mostrar asientos con al menos N alertas", 1,
                       min_value=1, max_value=5)
        exc = asientos.excepciones(df, marcas)
        exc = exc[exc["puntaje"] >= minimo]
        st.write(f"{len(exc)} de {len(df)} asientos. Una alerta requiere investigación; no prueba fraude.")
        st.dataframe(exc, hide_index=True)
        st.download_button("Descargar excepciones", csv(exc), "excepciones.csv", "text/csv")
    with t2:
        try:
            comparacion, r = asientos.benford(df["importe"])
        except ValueError as error:
            st.error(str(error))
            return
        if r["n"] < 300:
            st.warning("Con menos de 300 importes el resultado es poco confiable.")
        a, b, c = st.columns(3)
        a.metric("Importes analizados", r["n"])
        b.metric("Desviación media absoluta", f"{r['mad']:.4f}")
        c.metric("Chi cuadrado (crítico 15.51)", f"{r['chi2']:.2f}")
        st.info(f"Resultado según MAD: {r['conclusion']}")
        st.bar_chart(comparacion.set_index("digito")[["observado_pct", "esperado_pct"]], stack=False)
        st.dataframe(comparacion.round(2), hide_index=True)


def mod_informe():
    st.header("9. Hallazgos e informe de opinión")
    if tabla("hallazgos") is None:
        c1, c2 = st.columns(2)
        if c1.button("Usar hallazgos de ejemplo"):
            guardar_tabla("hallazgos", informe.ejemplo_hallazgos())
            st.rerun()
        if c2.button("Empezar sin hallazgos"):
            guardar_tabla("hallazgos", informe.hallazgos_vacios())
            st.rerun()
        return
    cc = st.column_config
    st.caption("Importe positivo: sobrestima el resultado; negativo: lo subestima.")
    with st.form("form_hallazgos"):
        editado = st.data_editor(
            tabla("hallazgos"), num_rows="dynamic", hide_index=True,
            key=f"ed_hallazgos_{st.session_state.version}",
            column_config={
                "area": cc.TextColumn("Área"), "condicion": cc.TextColumn("Condición"),
                "criterio": cc.TextColumn("Criterio"), "causa": cc.TextColumn("Causa"),
                "efecto": cc.TextColumn("Efecto"), "recomendacion": cc.TextColumn("Recomendación"),
                "importe": cc.NumberColumn("Importe", format="%.2f", default=0.0),
                "corregido": cc.CheckboxColumn("Corregido", default=False)})
        if st.form_submit_button("Guardar hallazgos"):
            editado = editado.fillna({c: "" for c in informe.COLUMNAS_HALLAZGOS[:-2]})
            editado["corregido"] = editado["corregido"].fillna(False).astype(bool)
            guardar_tabla("hallazgos", editado)
            st.rerun()
    hallazgos = tabla("hallazgos")
    requerir_estados()
    mat = materialidad_vigente()
    if not mat:
        st.info("Calcule la materialidad (módulo 5) para evaluar la opinión.")
        return
    r = informe.resumen_errores(hallazgos, mat["global"], mat["trivial"])
    st.subheader("Incorrecciones no corregidas (NIA 450)")
    a, b, c, d = st.columns(4)
    a.metric("Cantidad", r["cantidad"])
    b.metric("Efecto neto", dinero(r["neto"]))
    c.metric("Suma absoluta", dinero(r["bruto"]))
    d.metric("Materialidad", dinero(mat["global"]))
    if r["material"]:
        st.error("Las incorrecciones no corregidas son materiales por su importe.")
    elif r["bruto"] >= mat["global"]:
        st.warning("La suma absoluta supera la materialidad aunque el neto no: evalúe la compensación.")
    else:
        st.success("Por importe, no superan la materialidad. Evalúe también factores cualitativos.")
    st.subheader("Opinión (NIA 700 / 705)")
    cualitativa = campo(st.checkbox, "inc_cualitativa",
                        "Existe incorrección material por su naturaleza (factores cualitativos)", False)
    inc = r["material"] or cualitativa
    inc_gen = campo(st.checkbox, "inc_generalizada", "La incorrección es generalizada", False)
    lim = campo(st.checkbox, "lim_material", "Limitación al alcance con posibles efectos materiales", False)
    lim_gen = campo(st.checkbox, "lim_generalizada", "Los posibles efectos de la limitación son generalizados", False)
    opinion = informe.sugerir_opinion(inc, inc_gen, lim, lim_gen)
    st.info(f"Opinión sugerida: **{opinion}**")
    fundamento = campo(st.text_area, "fundamento", "Fundamento (describa la cuestión)", "")
    incert = ""
    if campo(st.checkbox, "hay_incertidumbre",
             "Incertidumbre material sobre empresa en funcionamiento, adecuadamente revelada (NIA 570)", False):
        incert = campo(st.text_area, "incertidumbre", "Describa la incertidumbre y la nota relacionada", "")
    ca = st.session_state.campos
    faltan = [n for n, v in (("entidad", ca.get("entidad")), ("auditor", ca.get("auditor"))) if not v]
    if not opinion.startswith("Opinión no modificada") and not fundamento.strip():
        faltan.append("fundamento de la opinión")
    if ca.get("hay_incertidumbre") and not incert.strip():
        faltan.append("descripción de la incertidumbre")
    if faltan:
        st.warning("Para generar el borrador complete: " + ", ".join(faltan) + ".")
    else:
        cierre = date.fromisoformat(ca.get("cierre") or date(date.today().year - 1, 12, 31).isoformat())
        info = {"entidad": ca["entidad"], "auditor": ca["auditor"],
                "cierre": cierre.strftime("%d/%m/%Y"), "marco": ca.get("marco", "las NIIF")}
        st.download_button(
            "Descargar borrador del informe (Word)",
            informe.informe_word(info, opinion, fundamento, hallazgos, incert), "borrador_informe.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    hojas = {"Encargo": pd.DataFrame(
                 [(k, str(v)) for k, v in ca.items() if k not in ("materialidad_calc", "muestra_meta")],
                 columns=["campo", "valor"]),
             "Materialidad": pd.DataFrame([{**mat, "justificacion": ca.get("justificacion", "")}]), "Estados": requerir_estados(),
             "Ratios": analisis.ratios(requerir_estados()), "Hallazgos": hallazgos}
    if tabla("riesgos") is not None:
        hojas["Riesgos"] = riesgos.evaluar(tabla("riesgos"), ca.get("riesgo_auditoria", 5) / 100)
    if tabla("muestra") is not None:
        hojas["Muestra"] = tabla("muestra")
    st.download_button("Descargar papeles de trabajo (Excel)", informe.papeles_excel(hojas),
                       "papeles_de_trabajo.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


MODULOS = {
    "1. Encargo": mod_encargo, "2. Estados financieros": mod_estados,
    "3. Análisis H/V": mod_analisis, "4. Ratios": mod_ratios,
    "5. Materialidad": mod_materialidad, "6. Riesgos": mod_riesgos,
    "7. Muestreo": mod_muestreo, "8. Asientos y Benford": mod_asientos,
    "9. Hallazgos e informe": mod_informe,
}


def main():
    iniciar()
    st.sidebar.title("📊 Auditoría Financiera")
    eleccion = st.sidebar.radio("Módulo", list(MODULOS))
    st.sidebar.divider()
    st.sidebar.caption("Los datos se pierden al cerrar la sesión: guarde su expediente.")
    guardado = st.sidebar.empty()  # se completa al final, con los cambios ya aplicados
    archivo = st.sidebar.file_uploader("Abrir expediente", type=["json"],
                                       key=f"exp_{st.session_state.version}")
    if archivo is not None and st.sidebar.button("Abrir"):
        try:
            reemplazar(*expediente.abrir(archivo.getvalue().decode("utf-8-sig")))
            st.rerun()
        except (datos.ErrorDatos, UnicodeDecodeError) as exc:
            st.sidebar.error(str(exc))
    try:
        MODULOS[eleccion]()
    except FaltanDatos as aviso:
        st.info(str(aviso))
    guardado.download_button(
        "💾 Guardar expediente",
        expediente.guardar(st.session_state.campos, st.session_state.tablas),
        "expediente.json", "application/json")


main()
