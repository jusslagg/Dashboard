"""Sincroniza porcentajes y penalidades de Personal desde el Excel fuente."""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from app import create_app, db  # noqa: E402
from app.models import (  # noqa: E402
    PersonalDistribucionHoras,
    ProyeccionMatriz,
    TarifacionCampania,
    VariableCampania,
)
from app.routes import registrar_historial  # noqa: E402
from app.routes import (  # noqa: E402
    aplicar_calculo_proyeccion,
    buscar_proyeccion_plp,
    fechas_feriadas_activas,
    filas_plp_desde_libro_operativo,
    normalizar_nombre_variable,
    snapshot_proyeccion,
)
from scripts.sincronizar_proyectados_excel import datos_tabla_mensual


SERVICIOS = ('Personal', 'Personal CX', 'Personal Soporte', 'Personal SMB')


def numero(valor) -> float:
    return float(valor or 0)


def valores_personal(sheet, year):
    codigos = {normalizar_nombre_variable(f'{servicio}{turno}')
               for servicio in SERVICIOS for turno in ('', ' nocturnidad')}
    valores = {}
    for _, _, campania, fila, columnas in datos_tabla_mensual(sheet):
        codigo = normalizar_nombre_variable(campania)
        if codigo not in codigos:
            continue
        for indice, mes in columnas:
            if mes.startswith(f'{year}-'):
                valores[codigo, mes] = numero(fila[indice])
    return valores


def sincronizar(archivo: Path, year: int) -> None:
    libro = load_workbook(archivo, data_only=True, read_only=True)
    requeridas = {"Horas", "Precios", "Variable", "Tarifacion"}
    requeridas.add("Desglose HORAS PERSONAL")
    faltantes = requeridas.difference(libro.sheetnames)
    if faltantes:
        raise ValueError(f"Faltan hojas requeridas: {', '.join(sorted(faltantes))}")

    horas, precios, variables, tarifaciones = (
        valores_personal(libro[nombre], year)
        for nombre in ('Horas', 'Precios', 'Variable', 'Tarifacion')
    )
    filas = filas_plp_desde_libro_operativo(archivo.read_bytes(), year)
    if not filas or len(filas) < 2:
        raise ValueError(f'El libro no trae filas de Personal para {year}')
    app = create_app()
    with app.app_context(), app.test_request_context("/"):
        antes = []
        despues = []
        feriados = fechas_feriadas_activas(year)
        horas_por_campania = defaultdict(float)
        for tipo, mes, campania, valor, *_ in filas[1:]:
            horas_por_campania[(tipo, campania, mes)] += valor

        horas_base_servicio = defaultdict(float)
        for (tipo, _campania, mes), valor in horas_por_campania.items():
            horas_base_servicio[(tipo, mes)] += valor

        cumplimiento_servicio = {}
        for (servicio, mes), horas_base in horas_base_servicio.items():
            diurno = normalizar_nombre_variable(servicio), mes
            nocturno = normalizar_nombre_variable(f'{servicio} nocturnidad'), mes
            horas_dia, horas_noche = horas[diurno], horas[nocturno]
            horas_facturables = horas_dia + horas_noche
            cumplimiento_servicio[servicio, mes] = horas_facturables / horas_base * 100
            distribucion = PersonalDistribucionHoras.query.filter_by(servicio=servicio, mes=mes).first()
            if not distribucion:
                distribucion = PersonalDistribucionHoras(servicio=servicio, year=year, mes=mes)
                db.session.add(distribucion)
            antes.append(distribucion.to_dict())
            distribucion.porcentaje_diurno = horas_dia / horas_facturables * 100 if horas_facturables else 100
            despues.append(distribucion.to_dict())

        claves_excel = set()
        for (tipo, campania, mes), valor in horas_por_campania.items():
            proyeccion = buscar_proyeccion_plp(tipo, campania, mes)
            if not proyeccion:
                proyeccion = ProyeccionMatriz(
                    cliente="Personal", campania=campania, year=year, mes=mes,
                    tipo_plp=tipo,
                )
                db.session.add(proyeccion)
                db.session.flush()
            claves_excel.add(proyeccion.id)
            antes.append(snapshot_proyeccion(proyeccion))
            aplicar_calculo_proyeccion(
                proyeccion,
                {
                    "cliente": "Personal",
                    "campania": campania,
                    "tipo_plp": tipo,
                    "horas_carga_manual": True,
                    "horas_requeridas_manual": numero(valor),
                    "carga_semanal_plp": proyeccion.carga_semanal or "L a V",
                    "carga_horaria_plp": proyeccion.carga_horaria or 6,
                    # El desglose contiene las horas base por campaña. La hoja
                    # Horas contiene el total facturable luego del cumplimiento.
                    # La misma relación servicio/mes se aplica a cada apertura.
                    "porcentaje_cumplimiento": cumplimiento_servicio[(tipo, mes)],
                    "jornadas": [],
                },
                mes,
                feriados,
            )
            despues.append(snapshot_proyeccion(proyeccion))

        # Una celda vacía en el desglose significa que esa campaña no aporta
        # horas ese mes. Se eliminan aperturas PLP viejas para que una carga
        # posterior no conserve datos de un archivo anterior.
        obsoletas = ProyeccionMatriz.query.filter(
            ProyeccionMatriz.year == year,
            ProyeccionMatriz.tipo_plp.isnot(None),
            ProyeccionMatriz.tipo_plp != "",
        ).all()
        for proyeccion in obsoletas:
            if proyeccion.id in claves_excel:
                continue
            antes.append(snapshot_proyeccion(proyeccion))
            db.session.delete(proyeccion)

        for registro in VariableCampania.query.filter_by(year=year):
            clave = normalizar_nombre_variable(registro.campania), registro.mes
            if clave not in variables or clave not in horas or clave not in precios:
                continue
            importe_horas = horas[clave] * precios[clave]
            antes.append(registro.to_dict())
            registro.porcentaje = variables[clave] / importe_horas * 100 if importe_horas else 0
            despues.append(registro.to_dict())

        for penalidad in TarifacionCampania.query.filter_by(year=year, concepto='Penalidad ADH'):
            clave = normalizar_nombre_variable(penalidad.campania), penalidad.mes
            if clave in tarifaciones:
                antes.append(penalidad.to_dict())
                penalidad.site = 'Personal'
                penalidad.monto = tarifaciones[clave]
                despues.append(penalidad.to_dict())

        registrar_historial(
            "edicion",
            "tarifaciones",
            str(year),
            f"Horas, porcentajes y penalidades de Personal {year} sincronizados desde {archivo.name}",
            antes={"registros": antes},
            despues={"registros": despues},
        )
        db.session.commit()
        print(f"Sincronizados {len(despues)} valores para {year} desde {archivo}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("archivo", type=Path, help="Ruta del Excel fuente")
    parser.add_argument("--year", type=int, default=2026)
    args = parser.parse_args()
    if not args.archivo.is_file():
        parser.error(f"No existe el archivo: {args.archivo}")
    sincronizar(args.archivo.resolve(), args.year)


if __name__ == "__main__":
    main()
