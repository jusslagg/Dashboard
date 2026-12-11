# filepath: app/routes.py
from flask import Blueprint, Response, abort, current_app, redirect, render_template, request, jsonify, send_file, session, url_for
from app import db, get_csrf_token
from app.operacion import anio_operativo
from app.personal_objetivos import recalcular_objetivos, reglas_plantilla
from app.models import AsignacionComercial, Campania, DashboardOperativo, DotacionClienteMensual, DotacionMensual, ExcepcionCalculo, Facturacion2026, FeriadoOperativo, GraficoDotacionMensual, HistorialCambio, HistoricoClienteMensual, JustificacionAjuste, NextGenDolar, NextGenProducto, NormalizacionNombreProyectado, PersonalDistribucionHoras, ProformaPersonal, ProyeccionMatriz, ProyeccionMatrizJornada, ProyeccionPrecio, RatioEliMensual, RatioEliIIMensual, ROLES_USUARIO, PUESTOS_POR_ROL, SeguimientoPersonalImportacion, canonizar_cliente_campania, normalizar_gerente, normalizar_jefe_site, normalizar_tipo_negocio_personal, permisos_perfil, SiteProyeccion, TarifacionCampania, Usuario, VariableCampania, redondear_moneda
from datetime import date, datetime, timedelta
import calendar
from collections import defaultdict
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from html import escape
from html.parser import HTMLParser
from functools import wraps
from difflib import SequenceMatcher
import csv
import io
import json
import math
import os
import re
import textwrap
import time
import unicodedata
import zipfile
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

main_bp = Blueprint('main', __name__)
ADMIN_KEY = os.getenv('ADMIN_ACTION_KEY')
CLAVE_PRUEBA_ACCIONES = os.getenv('DEV_ACTION_KEY')
LOGIN_ATTEMPTS = {}
LOGIN_BLOCKED_UNTIL = {}
LOGIN_WINDOW_SECONDS = int(os.getenv('LOGIN_WINDOW_SECONDS', '300'))
LOGIN_BLOCK_SECONDS = int(os.getenv('LOGIN_BLOCK_SECONDS', '300'))
LOGIN_MAX_ATTEMPTS = int(os.getenv('LOGIN_MAX_ATTEMPTS', '5'))
TIPO_VH_PERSONAL_COBRANZAS = 'Personal Cobranzas'
TIPOS_VH = [
    'Diurna',
    'Nocturna',
    'Feriado',
    'Capacitación',
    'Diurnas Feriado',
    'Nocturnas Feriado',
    'horas líder',
    'radio',
    TIPO_VH_PERSONAL_COBRANZAS,
]

COLUMNAS_IMPORTACION = [
    ('cliente', 'Cuenta'),
    ('subcampania', 'Sub campaña'),
    ('tipo_jornada', 'Tipo VH'),
    ('mes', 'Mes'),
    ('horas_objetivo', 'Objetivo Horas'),
    ('horas_facturadas', 'Horas Facturadas'),
    ('valor_hora', 'Valor Hora'),
    ('facturado_horas_manual', 'Facturado Horas'),
    ('tarifacion', 'Tarificacion'),
    ('unidad', 'Unidad'),
    ('porcentaje_variable', '% Variable'),
    ('variable_productivo', 'Variable productivo'),
    ('ajuste_bono_penalizacion', 'Penalizaciones bonos'),
    ('netx_gen', 'Facturacion Next Gen'),
    ('otros', 'Otros'),
    ('total_facturado_informado', 'Total Facturado'),
]

ALIAS_IMPORTACION = {
    'fecha': 'fecha',
    'fecha de carga': 'fecha',
    'mes': 'mes',
    'mes facturacion': 'mes',
    'mes facturación': 'mes',
    'cliente': 'cliente',
    'cuenta': 'cliente',
    'gerente': 'gerente',
    'jefe de site': 'jefe_site',
    'jefe_site': 'jefe_site',
    'campana': 'campania',
    'campaña': 'campania',
    'campania': 'campania',
    'sub campana': 'subcampania',
    'sub campaña': 'subcampania',
    'subcampania': 'subcampania',
    'tipo negocio': 'tipo_negocio',
    'tipo de negocio': 'tipo_negocio',
    'tipo_negocio': 'tipo_negocio',
    'negocio': 'tipo_negocio',
    'tipo de vh': 'tipo_jornada',
    'tipo vh': 'tipo_jornada',
    'tipo_jornada': 'tipo_jornada',
    'horas objetivo': 'horas_objetivo',
    'objetivo horas': 'horas_objetivo',
    'horas_objetivo': 'horas_objetivo',
    'horas facturadas': 'horas_facturadas',
    'horas_facturadas': 'horas_facturadas',
    'horas penalizadas': 'horas_penalizadas',
    'horas penalizacion adh': 'horas_penalizadas',
    'horas penalización adh': 'horas_penalizadas',
    'penalizacion adh horas': 'horas_penalizadas',
    'penalización adh horas': 'horas_penalizadas',
    'horas_penalizadas': 'horas_penalizadas',
    'valor hora objetivo': 'valor_hora_objetivo',
    'valor_hora_objetivo': 'valor_hora_objetivo',
    'valor hora facturado': 'valor_hora',
    'valor hora': 'valor_hora',
    'valor_hora': 'valor_hora',
    'facturado en horas': 'facturado_horas_manual',
    'facturado horas': 'facturado_horas_manual',
    'facturado_horas_manual': 'facturado_horas_manual',
    'tarifacion': 'tarifacion',
    'tarificacion': 'tarifacion',
    'tarifacion adicional': 'tarifacion',
    'tarificacion adicional': 'tarifacion',
    'importe fijo': 'importe_fijo',
    'importe fijo facturado': 'importe_fijo',
    'tarifa plana': 'importe_fijo',
    'facturacion fija': 'importe_fijo',
    'variable objetivo': 'variable_objetivo',
    'variable_objetivo': 'variable_objetivo',
    'bono objetivo': 'variable_objetivo',
    'objetivo facturacion bono': 'variable_objetivo',
    'objetivo facturación bono': 'variable_objetivo',
    'objetivo facturacion horas': 'control_objetivo_horas',
    'objetivo facturación horas': 'control_objetivo_horas',
    'facturacion objetivo': 'control_objetivo_total',
    'facturación objetivo': 'control_objetivo_total',
    'variable productivo': 'variable_productivo',
    'variable_productivo': 'variable_productivo',
    'tarifación': 'tarifacion',
    'bonos': 'bonos',
    'bono': 'bonos',
    'facturado bono': 'variable_productivo',
    'penalizaciones': 'penalizaciones',
    'penalizacion': 'penalizaciones',
    'penalizaciones bonos': 'ajuste_bono_penalizacion',
    'penalizaciones/bonos': 'ajuste_bono_penalizacion',
    'penalizaciones por incumplimientos': 'penalizaciones',
    'penalizacion por incumplimientos': 'penalizaciones',
    'netx gen': 'netx_gen',
    'next gen': 'netx_gen',
    'facturacion next gen': 'netx_gen',
    'facturación next gen': 'netx_gen',
    'netx_gen': 'netx_gen',
    'otros': 'otros',
    'unidad': 'unidad',
    '% variable': 'porcentaje_variable',
    'porcentaje variable': 'porcentaje_variable',
    'total facturado': 'total_facturado_informado',
}

class TablaHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.current_row = None
        self.current_cell = None
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.current_row = []
        elif tag in ('td', 'th') and self.current_row is not None:
            self.current_cell = []
            self.in_cell = True

    def handle_data(self, data):
        if self.in_cell and self.current_cell is not None:
            self.current_cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.in_cell:
            self.current_row.append(''.join(self.current_cell).strip())
            self.current_cell = None
            self.in_cell = False
        elif tag == 'tr' and self.current_row is not None:
            if any(cell for cell in self.current_row):
                self.rows.append(self.current_row)
            self.current_row = None


def crear_xlsx(headers, rows):
    def columna_excel(indice):
        nombre = ''
        indice += 1
        while indice:
            indice, resto = divmod(indice - 1, 26)
            nombre = chr(65 + resto) + nombre
        return nombre

    def fila_xml(valores, numero):
        celdas = []
        for indice, valor in enumerate(valores):
            referencia = f'{columna_excel(indice)}{numero}'
            texto = xml_escape(str(valor if valor is not None else ''))
            celdas.append(f'<c r="{referencia}" t="inlineStr"><is><t>{texto}</t></is></c>')
        return f'<row r="{numero}">' + ''.join(celdas) + '</row>'

    filas_xml = [fila_xml(headers, 1)]
    filas_xml.extend(fila_xml(row, numero) for numero, row in enumerate(rows, start=2))
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData>' + ''.join(filas_xml) + '</sheetData></worksheet>'
    )

    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archivo:
        archivo.writestr('[Content_Types].xml', (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '</Types>'
        ))
        archivo.writestr('_rels/.rels', (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>'
        ))
        archivo.writestr('xl/workbook.xml', (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Carga" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ))
        archivo.writestr('xl/_rels/workbook.xml.rels', (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '</Relationships>'
        ))
        archivo.writestr('xl/worksheets/sheet1.xml', sheet_xml)
    output.seek(0)
    return output.getvalue()


def validar_clave(data):
    clave = str((data or {}).get('clave') or '')
    return requiere_edicion() or (ADMIN_KEY and clave == ADMIN_KEY)


def validar_confirmacion_accion(data):
    data = data or {}
    usuario = usuario_actual()
    password = str(data.get('password_confirmacion') or '')
    clave = str(data.get('clave') or '')
    if usuario and password and usuario.check_password(password):
        return True
    if current_app.debug and CLAVE_PRUEBA_ACCIONES and clave == CLAVE_PRUEBA_ACCIONES:
        return True
    return False


def serializar_json(valor):
    return json.dumps(valor, ensure_ascii=False, default=str)


def snapshot_modelo(modelo):
    if hasattr(modelo, 'to_dict'):
        return modelo.to_dict()
    return {}


def cambios_entre(antes, despues):
    cambios = {}
    for clave in sorted(set(antes) | set(despues)):
        if clave == 'justificaciones':
            continue
        valor_antes = antes.get(clave)
        valor_despues = despues.get(clave)
        if valor_antes != valor_despues:
            cambios[clave] = {'antes': valor_antes, 'despues': valor_despues}
    return cambios


def registrar_historial(accion, entidad, entidad_id, resumen, antes=None, despues=None, detalle=None):
    usuario = usuario_actual()
    item = HistorialCambio(
        usuario_id=usuario.id if usuario else None,
        usuario_nombre=usuario.nombre if usuario else 'Sistema',
        usuario_email=usuario.email if usuario else None,
        accion=accion,
        entidad=entidad,
        entidad_id=str(entidad_id) if entidad_id is not None else None,
        resumen=resumen,
        detalle=detalle,
        antes=serializar_json(antes) if antes is not None else None,
        despues=serializar_json(despues) if despues is not None else None,
    )
    db.session.add(item)
    return item


def usuario_actual():
    usuario_id = session.get('usuario_id')
    if not usuario_id:
        return None
    return Usuario.query.get(usuario_id)


def usuario_actual_dict():
    usuario = usuario_actual()
    return usuario.to_dict() if usuario else None


def requiere_login():
    usuario = usuario_actual()
    return usuario is not None and usuario.activo


def requiere_admin():
    usuario = usuario_actual()
    return usuario is not None and usuario.activo and usuario.puede_administrar_usuarios


def requiere_full():
    usuario = usuario_actual()
    return usuario is not None and usuario.activo and usuario.es_superusuario


def requiere_entrega_desarrollo():
    usuario = usuario_actual()
    return usuario is not None and usuario.activo and usuario.puede_ver_entrega_desarrollo


def requiere_documentacion():
    return requiere_admin() or requiere_full()


def requiere_edicion():
    usuario = usuario_actual()
    return usuario is not None and usuario.activo and usuario.puede_editar


def requiere_carga():
    usuario = usuario_actual()
    return usuario is not None and usuario.activo and usuario.puede_cargar


def requiere_eliminacion():
    usuario = usuario_actual()
    return usuario is not None and usuario.activo and usuario.puede_eliminar


def respuesta_no_autorizado():
    if request.path.startswith('/api/'):
        return jsonify({'success': False, 'errores': ['No autorizado']}), 403
    if requiere_login():
        return redirect(url_for('main.index'))
    return redirect(url_for('main.login'))


def login_requerido(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not usuarios_registrados():
            return respuesta_no_autorizado()
        if not requiere_login():
            return respuesta_no_autorizado()
        usuario = usuario_actual()
        if usuario.debe_cambiar_password:
            if request.path.startswith('/api/'):
                return jsonify({'success': False, 'requiere_cambio_password': True, 'errores': ['Debe cambiar su contrasena temporal']}), 428
            return redirect(url_for('main.cambiar_password_obligatorio'))
        return func(*args, **kwargs)
    return wrapper


def permiso_requerido(verificador):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if not usuarios_registrados():
                return respuesta_no_autorizado()
            if not verificador():
                return respuesta_no_autorizado()
            usuario = usuario_actual()
            if usuario.debe_cambiar_password:
                if request.path.startswith('/api/'):
                    return jsonify({'success': False, 'requiere_cambio_password': True, 'errores': ['Debe cambiar su contrasena temporal']}), 428
                return redirect(url_for('main.cambiar_password_obligatorio'))
            return func(*args, **kwargs)
        return wrapper
    return decorator


admin_requerido = permiso_requerido(requiere_admin)
full_requerido = permiso_requerido(requiere_full)
entrega_desarrollo_requerida = permiso_requerido(requiere_entrega_desarrollo)
documentacion_requerida = permiso_requerido(requiere_documentacion)
carga_requerida = permiso_requerido(requiere_carga)
edicion_requerida = permiso_requerido(requiere_edicion)
eliminacion_requerida = permiso_requerido(requiere_eliminacion)


def edicion_si_mutacion_requerida(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        verificador = requiere_login if request.method in ('GET', 'HEAD', 'OPTIONS') else requiere_edicion
        if not verificador():
            return respuesta_no_autorizado()
        usuario = usuario_actual()
        if usuario.debe_cambiar_password:
            return respuesta_no_autorizado()
        return func(*args, **kwargs)
    return wrapper


RUTAS_DIRECTORIO = (
    '/reloj', '/indicadores', '/dotaciones', '/graficos-dotaciones',
    '/graficos-evolutivo-dotaciones', '/variacion-anual', '/variacion-horas-clientes',
    '/dashboard-operativo', '/historico-clientes', '/cumplimiento-horas-clientes',
    '/cumplimiento-facturacion-clientes', '/apertura-desvios-clientes', '/comparativo-interanual',
    '/comparativo-anual-clientes', '/ratio-eli', '/ratio-eli-ii', '/share',
    '/api/reloj', '/api/indicadores', '/api/dotaciones', '/api/graficos-dotaciones',
    '/api/graficos-evolutivo-dotaciones', '/api/variacion-anual',
    '/api/variacion-horas-clientes', '/api/dashboard-operativo',
    '/api/historico-clientes', '/api/cumplimiento-', '/api/apertura-desvios-clientes', '/api/comparativo-interanual',
    '/api/comparativo-anual-clientes', '/api/ratio-eli', '/api/ratio-eli-ii', '/api/share',
)
RUTAS_PROYECCIONES = (
    '/proyectados/exportar.xlsx',
    '/matriz-proyecciones', '/matriz-precios', '/suma-fija', '/resumen', '/unificado', '/variable',
    '/control-proyecciones', '/notificaciones-proyecciones', '/calendario-operativo', '/api/proyeccion',
    '/api/matriz-proyecciones', '/api/precios', '/api/suma-fija', '/api/variable',
    '/api/control-proyecciones', '/api/notificaciones-proyecciones', '/api/calendario-operativo', '/api/feriados',
    '/api/matriz-precios', '/api/resumen-proyeccion', '/api/unificado', '/api/sites-proyeccion',
    '/api/tarifaciones', '/api/next-gen', '/api/personal-distribucion',
)
RUTAS_PUBLICAS_AUTENTICADAS = (
    '/login', '/logout', '/cambiar-password', '/api/auth/', '/api/usuarios/setup',
    '/guia-usuario', '/api/sesion', '/favicon.ico',
)


def modulo_solicitado(path):
    if any(path.startswith(prefijo) for prefijo in RUTAS_DIRECTORIO):
        return 'directorio'
    # /resumen is a Proyectados page; /resumen-horas belongs to Facturación.
    if any(path.startswith(prefijo) and (prefijo != '/resumen' or path == '/resumen') for prefijo in RUTAS_PROYECCIONES):
        return 'proyecciones'
    if path.startswith(('/api/asignaciones', '/api/campanias')):
        return 'maestros_api'
    if path.startswith('/entrega-desarrollo'):
        return 'entrega_full'
    if path.startswith('/documentacion-tecnica'):
        return 'documentacion'
    if path.startswith(('/usuarios', '/api/usuarios', '/catalogos')):
        return 'usuarios'
    if path.startswith('/historial') or path.startswith('/api/historial'):
        return 'historial'
    if path.startswith(RUTAS_PUBLICAS_AUTENTICADAS):
        return None
    return 'facturacion'


@main_bp.before_request
def proteger_modulos_por_perfil():
    usuario = usuario_actual()
    if not usuario or not usuario.activo or usuario.debe_cambiar_password:
        return None
    modulo = modulo_solicitado(request.path)
    autorizado = (
        modulo is None
        or (modulo == 'facturacion' and usuario.puede_ver_facturacion)
        or (modulo == 'directorio' and usuario.puede_ver_directorio)
        or (modulo == 'proyecciones' and usuario.puede_ver_proyecciones)
        or (modulo == 'maestros_api' and (usuario.puede_administrar_usuarios or usuario.puede_cargar))
        or (modulo == 'usuarios' and usuario.puede_administrar_usuarios)
        or (modulo == 'entrega_full' and usuario.puede_ver_entrega_desarrollo)
        or (modulo == 'documentacion' and (usuario.puede_administrar_usuarios or usuario.es_superusuario))
        or (modulo == 'historial' and usuario.puede_eliminar)
    )
    if autorizado:
        return None
    if request.path == '/':
        if usuario.puede_ver_directorio:
            return redirect(url_for('main.reloj'))
        if usuario.puede_ver_proyecciones:
            return redirect(url_for('main.matriz_proyecciones'))
        # Un perfil válido puede no tener módulos de negocio asignados todavía.
        # En ese caso conserva el acceso a Ayuda en lugar de recibir un 403 al
        # completar correctamente el inicio de sesión.
        return redirect(url_for('main.guia_usuario'))
    if request.path.startswith('/api/'):
        return jsonify({'success': False, 'errores': ['El perfil no tiene acceso a este módulo']}), 403
    return Response('Acceso no autorizado para el perfil asignado.', status=403)


def usuarios_registrados():
    return Usuario.query.count() > 0


def requiere_configuracion_web():
    return current_app.config['WEB_INITIAL_SETUP'] and not usuarios_registrados()


def asegurar_administrador_inicial():
    """Promueve el primer usuario existente a administrador si aun no hay admin."""
    if not usuarios_registrados():
        return None
    if any(usuario.puede_administrar_usuarios for usuario in Usuario.query.all()):
        return None
    primer_usuario = Usuario.query.order_by(Usuario.creado_en.asc(), Usuario.id.asc()).first()
    if primer_usuario:
        rol_anterior = primer_usuario.rol
        primer_usuario.rol = 'Admin'
        registrar_historial(
            'edicion',
            'usuario',
            primer_usuario.id,
            f'Usuario inicial promovido a administrador: {primer_usuario.email}',
            antes={'rol': rol_anterior},
            despues={'rol': 'administrador'},
        )
        db.session.commit()
    return primer_usuario


def normalizar_email(email):
    return str(email or '').strip().lower()


def login_rate_key(email):
    forwarded = request.headers.get('X-Forwarded-For', '')
    ip = forwarded.split(',')[0].strip() or request.remote_addr or 'unknown'
    return f'{ip}:{normalizar_email(email)}'


def segundos_bloqueo_login(email):
    key = login_rate_key(email)
    hasta = LOGIN_BLOCKED_UNTIL.get(key)
    if hasta is None:
        return 0
    restantes = math.ceil(hasta - time.monotonic())
    if restantes <= 0:
        limpiar_login_fallido(email)
        return 0
    return restantes


def registrar_login_fallido(email):
    if segundos_bloqueo_login(email):
        return
    key = login_rate_key(email)
    now = time.monotonic()
    attempts = [item for item in LOGIN_ATTEMPTS.get(key, []) if now - item < LOGIN_WINDOW_SECONDS]
    attempts.append(now)
    LOGIN_ATTEMPTS[key] = attempts
    if len(attempts) >= LOGIN_MAX_ATTEMPTS:
        LOGIN_BLOCKED_UNTIL[key] = now + LOGIN_BLOCK_SECONDS


def limpiar_login_fallido(email):
    key = login_rate_key(email)
    LOGIN_ATTEMPTS.pop(key, None)
    LOGIN_BLOCKED_UNTIL.pop(key, None)


def respuesta_login_bloqueado(email, segundos):
    session['login_bloqueado_email'] = normalizar_email(email)
    return jsonify({
        'success': False,
        'errores': ['Demasiados intentos fallidos. Espera a que termine el temporizador para volver a ingresar.'],
        'retry_after': segundos,
    }), 429, {'Retry-After': str(segundos)}


def validar_usuario_payload(data, require_password=False):
    errores = []
    nombre = str(data.get('nombre', '')).strip()
    email = normalizar_email(data.get('email'))
    password = str(data.get('password', '') or '')
    rol = str(data.get('rol', 'usuario')).strip()
    puesto = str(data.get('puesto', '') or '').strip()

    if not nombre:
        errores.append('El nombre es obligatorio')
    if not email or '@' not in email:
        errores.append('El email es obligatorio y debe ser valido')
    if require_password and len(password) < 8:
        errores.append('La contrasena debe tener al menos 8 caracteres')
    if require_password and password and (
        password.lower() == password
        or password.upper() == password
        or not any(caracter.isdigit() for caracter in password)
    ):
        errores.append('La contrasena debe combinar mayusculas, minusculas y numeros')
    if rol not in ROLES_USUARIO:
        errores.append('El rol no es valido')
    elif puesto and puesto not in PUESTOS_POR_ROL.get(rol, ()):
        errores.append('El puesto no corresponde al perfil seleccionado')
    elif rol != 'Full' and not puesto:
        errores.append('El puesto es obligatorio')
    return errores


MODULOS_PERMISO = {
    'facturacion_total', 'facturacion_asignada', 'rmo_santander', 'rmo_multi_co',
    'rmo_multi_sq', 'rmo_personal', 'directorio', 'proyecciones',
}


def normalizar_permisos_usuario(valor):
    if valor is None:
        return None
    if not isinstance(valor, dict):
        raise ValueError('Los permisos deben enviarse como un objeto')
    return {
        'visualizar': bool(valor.get('visualizar', True)),
        'cargar': bool(valor.get('cargar', False)),
        'editar': bool(valor.get('editar', False)),
        'eliminar': bool(valor.get('eliminar', False)),
        'administrar_perfiles': bool(valor.get('administrar_perfiles', False)),
        'modulos': sorted(set(valor.get('modulos') or ()) & MODULOS_PERMISO),
    }


def filtrar_valores_exactos(query, columna, valores):
    if isinstance(valores, list):
        return query.filter(columna.in_(valores))
    return query.filter(columna == valores)


def aplicar_filtros(
    query,
    year=None,
    mes=None,
    cliente=None,
    gerente=None,
    jefe_site=None,
    campania=None,
    subcampania=None,
    tipo_negocio=None,
    horas_objetivo_min=None,
    horas_objetivo_max=None,
    horas_facturadas_min=None,
    horas_facturadas_max=None,
):
    usuario = usuario_actual()
    if usuario and usuario.activo and not usuario.puede_acceder('facturacion_total'):
        # El gerente es el nivel jerárquico superior: al seleccionarlo se incluyen
        # automáticamente todos sus jefes, clientes y campañas de Datos Maestros.
        if usuario.gerente_asignado:
            query = query.filter(func.lower(Facturacion2026.gerente) == usuario.gerente_asignado.lower())
        elif usuario.jefe_site_asignado:
            query = query.filter(func.lower(Facturacion2026.jefe_site) == usuario.jefe_site_asignado.lower())
    if year:
        years = year if isinstance(year, list) else [year]
        condiciones = [Facturacion2026.mes.like(f'{valor}-%') for valor in years]
        query = query.filter(or_(*condiciones))
    if mes:
        if isinstance(mes, list):
            query = query.filter(Facturacion2026.mes.in_(mes))
        else:
            query = query.filter(Facturacion2026.mes == mes)
    if cliente:
        query = filtrar_valores_exactos(query, Facturacion2026.cliente, cliente)
    if gerente:
        query = filtrar_valores_exactos(query, Facturacion2026.gerente, gerente)
    if jefe_site:
        query = filtrar_valores_exactos(query, Facturacion2026.jefe_site, jefe_site)
    if campania:
        query = filtrar_valores_exactos(query, Facturacion2026.campania, campania)
    if subcampania:
        query = filtrar_valores_exactos(query, Facturacion2026.subcampania, subcampania)
    if tipo_negocio:
        query = filtrar_valores_exactos(query, Facturacion2026.tipo_negocio, tipo_negocio)
    if horas_objetivo_min is not None:
        query = query.filter(Facturacion2026.horas_objetivo >= horas_objetivo_min)
    if horas_objetivo_max is not None:
        query = query.filter(Facturacion2026.horas_objetivo <= horas_objetivo_max)
    if horas_facturadas_min is not None:
        query = query.filter(Facturacion2026.horas_facturadas >= horas_facturadas_min)
    if horas_facturadas_max is not None:
        query = query.filter(Facturacion2026.horas_facturadas <= horas_facturadas_max)
    return query


def numero_request(nombre):
    valor = request.args.get(nombre)
    if valor in (None, ''):
        return None
    try:
        return float(valor)
    except ValueError:
        return None


def mes_valido(valor):
    if not valor:
        return None
    texto = str(valor).strip()
    if texto.replace('.', '', 1).isdigit():
        return fecha_excel(float(texto)).strftime('%Y-%m')
    try:
        return datetime.strptime(texto, '%Y-%m').strftime('%Y-%m')
    except ValueError:
        pass
    for formato in ('%m/%Y', '%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(texto, formato).strftime('%Y-%m')
        except ValueError:
            continue
    return None


def normalizar_header(valor):
    texto = str(valor or '').strip().lower().replace('_', ' ')
    texto = ''.join(
        caracter for caracter in unicodedata.normalize('NFD', texto)
        if unicodedata.category(caracter) != 'Mn'
    )
    return ' '.join(texto.split())


ALIAS_MIXTO_ESTABLES = {
    'mixto bs as',
    'santander mixto bs as',
    'santander mixto estables',
}
ALIAS_MIXTO_INGRESOS = {
    'santander mixto bs as ingresos',
    'santander mixto ingresos',
}


def nombre_campania_canonico(valor, subcampania=None):
    """Unifica los nombres históricos de los servicios Mixto de Santander."""
    clave = normalizar_header(valor)
    subclave = normalizar_header(subcampania)
    if clave in ALIAS_MIXTO_INGRESOS or subclave in ALIAS_MIXTO_INGRESOS:
        return 'Mixto Ingresos'
    if clave in ALIAS_MIXTO_ESTABLES:
        if 'ingresos' in subclave:
            return 'Mixto Ingresos'
        return 'Mixto Estables'
    return str(valor or '').strip()


def normalizar_identidad_campania(data):
    """Aplica el nombre canónico sin alterar otras dimensiones comerciales."""
    campania_original = data.get('campania')
    subcampania_original = data.get('subcampania')
    campania = nombre_campania_canonico(campania_original, subcampania_original)
    subcampania = nombre_campania_canonico(subcampania_original)
    if campania == 'Mixto Ingresos':
        subcampania = 'Mixto Ingresos'
    elif campania == 'Mixto Estables' and normalizar_header(subcampania_original) in ALIAS_MIXTO_ESTABLES:
        subcampania = 'Mixto Estables'
    if campania_original is not None:
        data['campania'] = campania
    if subcampania_original is not None:
        data['subcampania'] = subcampania
    return data


def normalizar_site(valor):
    site = str(valor or '').strip()
    clave = normalizar_header(site).replace(' ', '')
    if 'multicuent' in clave or 'multicamp' in clave:
        return 'Gerencia Multicampaña'
    return site


def filas_maestras_proyeccion(incluir_next_gen=False):
    """Devuelve una fila única por Cuenta/Campaña vigente en Datos Maestros."""
    asignaciones = AsignacionComercial.query.filter_by(activa=True).order_by(
        AsignacionComercial.cliente,
        AsignacionComercial.campania,
        AsignacionComercial.id,
    ).all()
    filas = []
    vistas = set()
    for asignacion in asignaciones:
        if asignacion.es_next_gen and not incluir_next_gen:
            continue
        cliente = str(asignacion.cliente or '').strip()
        campania = str(asignacion.campania or '').strip()
        if not cliente or not campania:
            continue
        clave = (normalizar_header(cliente), normalizar_header(campania))
        if clave in vistas:
            continue
        vistas.add(clave)
        filas.append({
            'cliente': cliente,
            'campania': campania,
            'site': normalizar_site(asignacion.gerente or asignacion.jefe_site or 'Sin site'),
            'es_next_gen': bool(asignacion.es_next_gen),
        })
    return filas


def jefe_personal_por_servicio(*valores):
    texto = normalizar_header(' '.join(str(valor or '') for valor in valores))
    if 'soporte' in texto or 'smb' in texto:
        return 'Walter Canalini'
    if 'retencion' in texto:
        return 'Alejandro Del Soto'
    if 'ventas' in texto or re.search(r'\bgcr\b', texto):
        return 'Pablo Chanampa'
    return 'Micaela Antelo'


def segmento_personal_por_servicio(*valores):
    """Clasifica altas nuevas; Datos Maestros conserva la decisión posterior."""
    texto = normalizar_header(' '.join(str(valor or '') for valor in valores))
    if 'capacitacion' in texto:
        return None
    if 'personal pay' in texto:
        return 'Personal Pay'
    if 'smb' in texto:
        return 'SMB'
    if 'retencion' in texto:
        return 'Retención'
    if 'soporte' in texto or 'rrss' in texto or 'provision digital' in texto or 'especializada movil' in texto:
        return 'Soporte'
    if 'ventas' in texto or 'cobranzas' in texto or re.search(r'\bgcr\b', texto):
        return 'Ventas'
    if 'whatsapp' in texto or texto.startswith('ws '):
        return 'Customer Digital'
    if any(clave in texto for clave in ('customer', 'abonos', 'degradados', 'validacion')):
        return 'Customer'
    return None


def segmento_inferido_asignacion(cliente, *valores):
    if not normalizar_header(cliente).startswith('personal'):
        return None
    return segmento_personal_por_servicio(*valores)


def normalizar_tipo_vh(valor):
    texto = str(valor or '').strip()
    clave = normalizar_header(texto)
    equivalencias = {
        'diurna': 'Diurna', 'diurnas': 'Diurna', 'diurno': 'Diurna', 'horas diurnas': 'Diurna',
        'horas': 'Diurna',
        'nocturna': 'Nocturna', 'nocturnas': 'Nocturna', 'nocturno': 'Nocturna', 'horas nocturnas': 'Nocturna',
        'feriado': 'Feriado', 'feriados': 'Feriado',
        'horas feriado': 'Feriado',
        'capacitacion': 'Capacitación', 'capacitaciones': 'Capacitación',
        'diurna feriado': 'Diurnas Feriado', 'diurnas feriado': 'Diurnas Feriado',
        'diurna f': 'Diurnas Feriado', 'diurnas f': 'Diurnas Feriado',
        'nocturna feriado': 'Nocturnas Feriado', 'nocturnas feriado': 'Nocturnas Feriado',
        'nocturna f': 'Nocturnas Feriado', 'nocturnas f': 'Nocturnas Feriado',
        'horas lider': 'horas líder', 'hora lider': 'horas líder',
        'radio': 'radio',
        'personal cobranzas': TIPO_VH_PERSONAL_COBRANZAS,
    }
    if clave in equivalencias:
        return equivalencias[clave]
    return texto


def facturacion_por_anio(query, year):
    """Filtra por el período contable informado, no por la fecha de carga."""
    return query.filter(Facturacion2026.mes.like(f'{int(year):04d}-%'))


def anios_facturacion_disponibles():
    """Años presentes en el campo Mes de Facturación."""
    anios = set()
    for (mes,) in db.session.query(Facturacion2026.mes).distinct().all():
        texto = str(mes or '').strip()
        if len(texto) >= 4 and texto[:4].isdigit():
            anios.add(int(texto[:4]))
    return anios


def es_personal_cobranzas(data):
    return normalizar_tipo_vh(data.get('tipo_jornada')) == TIPO_VH_PERSONAL_COBRANZAS


def resolver_header(valor):
    normalizado = normalizar_header(valor)
    if normalizado in ALIAS_IMPORTACION:
        return ALIAS_IMPORTACION[normalizado]
    if 'camp' in normalizado and 'sub' in normalizado:
        return 'subcampania'
    if 'camp' in normalizado:
        return 'campania'
    if 'jefe' in normalizado and 'site' in normalizado:
        return 'jefe_site'
    return None


def parse_numero(valor):
    if valor in (None, ''):
        return 0
    if isinstance(valor, (int, float)):
        return float(valor)

    texto = str(valor).strip()
    if not texto:
        return 0

    negativo = False
    if texto.startswith('(') and texto.endswith(')'):
        negativo = True
        texto = texto[1:-1]

    texto = texto.replace('\xa0', '').replace(' ', '')
    for simbolo in ('$', '€', '£', 'ARS', 'USD'):
        texto = texto.replace(simbolo, '')
        texto = texto.replace(simbolo.lower(), '')
    texto = texto.replace("'", '')

    if texto.startswith('-'):
        negativo = True
        texto = texto[1:]
    elif texto.endswith('-'):
        negativo = True
        texto = texto[:-1]

    if not texto:
        return 0

    ultimo_punto = texto.rfind('.')
    ultima_coma = texto.rfind(',')
    if ultimo_punto != -1 and ultima_coma != -1:
        separador_decimal = '.' if ultimo_punto > ultima_coma else ','
        separador_miles = ',' if separador_decimal == '.' else '.'
        texto = texto.replace(separador_miles, '')
        texto = texto.replace(separador_decimal, '.')
    elif ultima_coma != -1:
        partes = texto.split(',')
        if len(partes) == 2 and len(partes[-1]) == 3 and len(partes[0]) <= 3:
            texto = ''.join(partes)
        elif len(partes[-1]) in (1, 2, 3):
            texto = ''.join(partes[:-1]).replace('.', '') + '.' + partes[-1]
        else:
            texto = ''.join(partes)
    elif ultimo_punto != -1:
        partes = texto.split('.')
        if len(partes) > 2 and len(partes[-1]) == 3:
            texto = ''.join(partes)
        elif len(partes) > 2:
            texto = ''.join(partes[:-1]) + '.' + partes[-1]
        elif len(partes) == 2 and len(partes[-1]) == 3 and len(partes[0]) <= 3:
            texto = ''.join(partes)

    numero = float(texto)
    if negativo:
        numero *= -1
    return numero


def fecha_excel(valor):
    return (datetime(1899, 12, 30) + timedelta(days=float(valor))).date()


def parse_fecha(valor):
    texto = str(valor or '').strip()
    if texto.replace('.', '', 1).isdigit():
        return fecha_excel(float(texto))
    for formato in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y'):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise ValueError('Fecha invalida. Use YYYY-MM-DD o DD/MM/YYYY')


def obtener_excepcion_calculo(cliente, campania):
    return ExcepcionCalculo.query.filter(
        func.lower(ExcepcionCalculo.cliente) == str(cliente or '').strip().lower(),
        func.lower(ExcepcionCalculo.campania) == str(campania or '').strip().lower(),
        ExcepcionCalculo.activa.is_(True),
    ).first()


def obtener_configuracion_campania(cliente, campania):
    return Campania.query.filter(
        func.lower(Campania.cliente) == str(cliente or '').strip().lower(),
        func.lower(Campania.nombre) == str(campania or '').strip().lower(),
    ).first()


def aplicar_configuracion_valor_hora(data, exigir_configuracion=True):
    campania = obtener_configuracion_campania(data.get('cliente'), data.get('campania'))
    if (not campania or campania.valor_hora_variable is None) and exigir_configuracion:
        raise ValueError('Debe indicar una sola vez si el valor hora de esta campaña es variable')
    if not campania or campania.valor_hora_variable is None:
        return campania
    if campania.valor_hora_variable is False:
        data['valor_hora'] = data.get('valor_hora_objetivo')
    return campania


def aplicar_excepcion_calculo(data, exigir_configuracion=True, preservar_facturado_manual=False):
    normalizar_identidad_campania(data)
    if data.get('es_next_gen'):
        data['facturado_horas_manual'] = None
        return None
    # Una importación ya conciliada es la fuente definitiva: no se recalculan
    # valores hora ni se aplican porcentajes configurados para la carga manual.
    if preservar_facturado_manual:
        if data.get('facturado_horas_manual') not in (None, '') and parse_numero(data.get('facturado_horas_manual')) < 0:
            raise ValueError('Facturado en horas no puede ser negativo')
        data['importe_fijo'] = None
        return obtener_excepcion_calculo(data.get('cliente'), data.get('campania'))
    if data.get('_excepcion_calculo_aplicada'):
        return obtener_excepcion_calculo(data.get('cliente'), data.get('campania'))
    aplicar_configuracion_valor_hora(data, exigir_configuracion=exigir_configuracion)
    excepcion = obtener_excepcion_calculo(data.get('cliente'), data.get('campania'))
    if not excepcion or excepcion.tipo_calculo not in (
        'facturado_horas_manual',
        'facturado_manual_ajustes_vh',
        'separar_ajuste_vh',
    ):
        data['facturado_horas_manual'] = None
        return None
    if not data.get('_excepcion_calculo_aplicada'):
        if excepcion.tipo_calculo in ('facturado_manual_ajustes_vh', 'separar_ajuste_vh'):
            vh_objetivo_base = parse_numero(data.get('valor_hora_objetivo') or data.get('valor_hora'))
            vh_alcanzado_base = parse_numero(data.get('valor_hora'))
            if excepcion.tipo_calculo == 'facturado_manual_ajustes_vh':
                data['valor_hora_objetivo'] = vh_objetivo_base * (1 + (excepcion.ajuste_vh_objetivo_pct or 0) / 100)
                data['valor_hora'] = vh_alcanzado_base * (1 + (excepcion.ajuste_vh_alcanzado_pct or 0) / 100)
            else:
                data['valor_hora_objetivo'] = vh_objetivo_base
                data['valor_hora'] = vh_alcanzado_base
            data['variable_objetivo'] = parse_numero(data.get('horas_objetivo')) * (
                data['valor_hora_objetivo'] - data['valor_hora']
            )
            data['objetivo_separar_ajuste_vh'] = True
        data['_excepcion_calculo_aplicada'] = True
    if excepcion.tipo_calculo == 'separar_ajuste_vh':
        data['facturado_horas_manual'] = None
        data['importe_fijo'] = None
        return excepcion
    horas = parse_numero(data.get('horas_facturadas'))
    facturado = parse_numero(data.get('facturado_horas_manual'))
    if horas <= 0:
        raise ValueError('Las horas facturadas deben ser mayores a 0 para calcular el valor hora')
    if facturado < 0:
        raise ValueError('Facturado en horas no puede ser negativo')
    if excepcion.tipo_calculo == 'facturado_horas_manual':
        data['valor_hora'] = facturado / horas
    data['importe_fijo'] = None
    return excepcion


def preparar_payload_edicion_facturacion(registro, data):
    """Conserva las fuentes manuales que el formulario de Control no edita."""
    if registro.facturado_horas_manual is not None and data.get('facturado_horas_manual') in (None, ''):
        data['facturado_horas_manual'] = registro.facturado_horas_manual

    excepcion = obtener_excepcion_calculo(data.get('cliente'), data.get('campania'))
    if excepcion and excepcion.tipo_calculo == 'facturado_manual_ajustes_vh':
        # Los valores que muestra Control ya tienen aplicados estos porcentajes.
        # Marcarlos evita aplicarlos por segunda vez durante una edición.
        data['_excepcion_calculo_aplicada'] = True
    return data


def crear_registro_facturacion(data, exigir_configuracion_valor_hora=True, preservar_facturado_manual=False):
    normalizar_identidad_campania(data)
    fecha = parse_fecha(data['fecha'])
    mes = mes_valido(data.get('mes'))
    if not mes:
        raise ValueError('El mes de facturacion no es valido')

    aplicar_excepcion_calculo(
        data,
        exigir_configuracion=exigir_configuracion_valor_hora,
        preservar_facturado_manual=preservar_facturado_manual,
    )
    registro = Facturacion2026(
        fecha=fecha,
        mes=mes,
        cliente=data['cliente'].strip(),
        gerente=data.get('gerente', '').strip(),
        jefe_site=data.get('jefe_site', '').strip(),
        campania=data.get('campania', '').strip(),
        subcampania=data.get('subcampania', '').strip(),
        tipo_negocio=str(data.get('tipo_negocio') or '').strip() or None,
        es_next_gen=bool(data.get('es_next_gen')),
        objetivo_separar_ajuste_vh=bool(data.get('objetivo_separar_ajuste_vh')),
        tipo_jornada=normalizar_tipo_vh(data['tipo_jornada']),
        horas_objetivo=parse_numero(data.get('horas_objetivo')),
        horas_facturadas=parse_numero(data.get('horas_facturadas')),
        horas_penalizadas=parse_numero(data.get('horas_penalizadas')),
        valor_hora_objetivo=parse_numero(data.get('valor_hora_objetivo') or data.get('valor_hora')),
        valor_hora=parse_numero(data.get('valor_hora')),
        facturado_horas_manual=parse_numero(data.get('facturado_horas_manual')) if data.get('facturado_horas_manual') not in (None, '') else None,
        total_facturado_manual=parse_numero(data.get('total_facturado_manual')) if data.get('total_facturado_manual') not in (None, '') else None,
        control_facturado_horas=parse_numero(data.get('control_facturado_horas')) if data.get('control_facturado_horas') not in (None, '') else None,
        control_variable_productivo=parse_numero(data.get('control_variable_productivo')) if data.get('control_variable_productivo') not in (None, '') else None,
        control_penalizaciones_bonos=parse_numero(data.get('control_penalizaciones_bonos')) if data.get('control_penalizaciones_bonos') not in (None, '') else None,
        control_total_facturado=parse_numero(data.get('control_total_facturado')) if data.get('control_total_facturado') not in (None, '') else None,
        control_objetivo_total=parse_numero(data.get('control_objetivo_total')) if data.get('control_objetivo_total') not in (None, '') else None,
        control_objetivo_horas=parse_numero(data.get('control_objetivo_horas')) if data.get('control_objetivo_horas') not in (None, '') else None,
        tarifacion=parse_numero(data.get('tarifacion')) if data.get('tarifacion') not in (None, '') else None,
        importe_fijo=parse_numero(data.get('importe_fijo')) if data.get('importe_fijo') not in (None, '') else None,
        variable_objetivo=parse_numero(data.get('variable_objetivo')),
        variable_productivo=parse_numero(data.get('variable_productivo')),
        bonos=parse_numero(data.get('bonos')),
        penalizaciones=normalizar_importe_ajuste('penalizaciones', data.get('penalizaciones')),
        netx_gen=parse_numero(data.get('netx_gen')),
        otros=parse_numero(data.get('otros')),
    )
    db.session.add(registro)
    guardar_justificaciones(registro, data)
    asegurar_asignacion_desde_registro(registro)
    return registro


def actualizar_registro_facturacion(registro, data, exigir_configuracion_valor_hora=True, preservar_facturado_manual=False):
    normalizar_identidad_campania(data)
    fecha = parse_fecha(data['fecha'])
    mes = mes_valido(data.get('mes'))
    if not mes:
        raise ValueError('El mes de facturacion no es valido')

    aplicar_excepcion_calculo(
        data,
        exigir_configuracion=exigir_configuracion_valor_hora,
        preservar_facturado_manual=preservar_facturado_manual,
    )
    registro.fecha = fecha
    registro.mes = mes
    registro.cliente = data['cliente'].strip()
    registro.gerente = data.get('gerente', '').strip()
    registro.jefe_site = data.get('jefe_site', '').strip()
    registro.campania = data.get('campania', '').strip()
    registro.subcampania = data.get('subcampania', '').strip()
    registro.tipo_negocio = str(data.get('tipo_negocio') or '').strip() or None
    registro.es_next_gen = bool(data.get('es_next_gen'))
    registro.objetivo_separar_ajuste_vh = bool(data.get('objetivo_separar_ajuste_vh'))
    registro.tipo_jornada = normalizar_tipo_vh(data['tipo_jornada'])
    registro.horas_objetivo = parse_numero(data.get('horas_objetivo'))
    registro.horas_facturadas = parse_numero(data.get('horas_facturadas'))
    registro.horas_penalizadas = parse_numero(data.get('horas_penalizadas'))
    registro.valor_hora_objetivo = parse_numero(data.get('valor_hora_objetivo') or data.get('valor_hora'))
    registro.valor_hora = parse_numero(data.get('valor_hora'))
    registro.facturado_horas_manual = parse_numero(data.get('facturado_horas_manual')) if data.get('facturado_horas_manual') not in (None, '') else None
    registro.total_facturado_manual = parse_numero(data.get('total_facturado_manual')) if data.get('total_facturado_manual') not in (None, '') else None
    registro.control_facturado_horas = parse_numero(data.get('control_facturado_horas')) if data.get('control_facturado_horas') not in (None, '') else None
    registro.control_variable_productivo = parse_numero(data.get('control_variable_productivo')) if data.get('control_variable_productivo') not in (None, '') else None
    registro.control_penalizaciones_bonos = parse_numero(data.get('control_penalizaciones_bonos')) if data.get('control_penalizaciones_bonos') not in (None, '') else None
    registro.control_total_facturado = parse_numero(data.get('control_total_facturado')) if data.get('control_total_facturado') not in (None, '') else None
    registro.control_objetivo_total = parse_numero(data.get('control_objetivo_total')) if data.get('control_objetivo_total') not in (None, '') else None
    registro.control_objetivo_horas = parse_numero(data.get('control_objetivo_horas')) if data.get('control_objetivo_horas') not in (None, '') else None
    registro.mes_apertura_origen = None
    registro.tarifacion = parse_numero(data.get('tarifacion')) if data.get('tarifacion') not in (None, '') else None
    registro.importe_fijo = parse_numero(data.get('importe_fijo')) if data.get('importe_fijo') not in (None, '') else None
    registro.variable_objetivo = parse_numero(data.get('variable_objetivo'))
    registro.variable_productivo = parse_numero(data.get('variable_productivo'))
    registro.bonos = parse_numero(data.get('bonos'))
    registro.penalizaciones = normalizar_importe_ajuste('penalizaciones', data.get('penalizaciones'))
    registro.netx_gen = parse_numero(data.get('netx_gen'))
    registro.otros = parse_numero(data.get('otros'))
    guardar_justificaciones(registro, data)
    asegurar_asignacion_desde_registro(registro)
    return registro


def query_reemplazo_importacion(data):
    fecha = parse_fecha(data['fecha'])
    return Facturacion2026.query.filter(
        Facturacion2026.fecha == fecha,
        Facturacion2026.cliente == data['cliente'].strip(),
        Facturacion2026.gerente == data.get('gerente', '').strip(),
        Facturacion2026.jefe_site == data.get('jefe_site', '').strip(),
        Facturacion2026.campania == data.get('campania', '').strip(),
        Facturacion2026.subcampania == data.get('subcampania', '').strip(),
        Facturacion2026.tipo_jornada == normalizar_tipo_vh(data.get('tipo_jornada')),
        Facturacion2026.tipo_negocio == (str(data.get('tipo_negocio') or '').strip() or None),
    )


def query_reemplazo_personal_mes(data):
    """Foto mensual completa de Personal; no incluye ningún otro cliente."""
    mes = mes_valido(data.get('mes'))
    return Facturacion2026.query.filter(
        Facturacion2026.mes == mes,
        func.lower(Facturacion2026.cliente).like('personal%'),
        Facturacion2026.es_next_gen.is_(False),
    )


def clave_reemplazo_importacion(data):
    fecha = parse_fecha(data['fecha']).isoformat()
    return '|'.join([
        fecha,
        data['cliente'].strip(),
        data.get('gerente', '').strip(),
        data.get('jefe_site', '').strip(),
        data.get('campania', '').strip(),
        data.get('subcampania', '').strip(),
        normalizar_tipo_vh(data.get('tipo_jornada')),
        str(data.get('tipo_negocio') or '').strip(),
    ])


def clave_reemplazo_personal_mes(data):
    return f'personal|{mes_valido(data.get("mes"))}'


def detalle_conflicto_importacion(indice, item, existentes):
    return {
        'fila': indice,
        'fecha': parse_fecha(item['fecha']).isoformat(),
        'mes': mes_valido(item.get('mes')),
        'cliente': item['cliente'].strip(),
        'gerente': item.get('gerente', '').strip(),
        'jefe_site': item.get('jefe_site', '').strip(),
        'campania': item.get('campania', '').strip(),
        'subcampania': item.get('subcampania', '').strip(),
        'tipo_negocio': str(item.get('tipo_negocio') or '').strip(),
        'existentes': [registro.id for registro in existentes],
    }


def filas_desde_csv(contenido):
    muestra = contenido[:2048]
    try:
        dialecto = csv.Sniffer().sniff(muestra, delimiters=';,|\t,')
    except csv.Error:
        dialecto = csv.excel
        dialecto.delimiter = ';'
    return list(csv.reader(io.StringIO(contenido), dialecto))


def decodificar_texto_importacion(contenido_bytes):
    for encoding in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            return contenido_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return contenido_bytes.decode('utf-8-sig', errors='replace')


def filas_desde_html(contenido):
    parser = TablaHTMLParser()
    parser.feed(contenido)
    return parser.rows


def indice_columna(celda_ref):
    letras = ''.join(caracter for caracter in celda_ref if caracter.isalpha())
    indice = 0
    for letra in letras:
        indice = indice * 26 + (ord(letra.upper()) - ord('A') + 1)
    return indice - 1


def filas_desde_xlsx(contenido_bytes):
    ns = {
        'main': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
        'rel': 'http://schemas.openxmlformats.org/package/2006/relationships',
    }
    with zipfile.ZipFile(io.BytesIO(contenido_bytes)) as archivo:
        shared_strings = []
        if 'xl/sharedStrings.xml' in archivo.namelist():
            root = ET.fromstring(archivo.read('xl/sharedStrings.xml'))
            for item in root.findall('main:si', ns):
                textos = [nodo.text or '' for nodo in item.findall('.//main:t', ns)]
                shared_strings.append(''.join(textos))

        sheet_path = 'xl/worksheets/sheet1.xml'
        if 'xl/workbook.xml' in archivo.namelist() and 'xl/_rels/workbook.xml.rels' in archivo.namelist():
            workbook = ET.fromstring(archivo.read('xl/workbook.xml'))
            rels = ET.fromstring(archivo.read('xl/_rels/workbook.xml.rels'))
            first_sheet = workbook.find('main:sheets/main:sheet', ns)
            if first_sheet is not None:
                rel_id = first_sheet.attrib.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
                for rel in rels.findall('rel:Relationship', ns):
                    if rel.attrib.get('Id') == rel_id:
                        target = rel.attrib.get('Target', 'worksheets/sheet1.xml').replace('\\', '/').lstrip('/')
                        sheet_path = target if target.startswith('xl/') else f'xl/{target}'
                        break

        sheet = ET.fromstring(archivo.read(sheet_path))
        filas = []
        for row in sheet.findall('.//main:row', ns):
            valores = []
            for cell in row.findall('main:c', ns):
                ref = cell.attrib.get('r', '')
                indice = indice_columna(ref) if ref else len(valores)
                while len(valores) <= indice:
                    valores.append('')

                tipo = cell.attrib.get('t')
                valor = ''
                if tipo == 'inlineStr':
                    textos = [nodo.text or '' for nodo in cell.findall('.//main:t', ns)]
                    valor = ''.join(textos)
                else:
                    value_node = cell.find('main:v', ns)
                    if value_node is not None:
                        valor = value_node.text or ''
                        if tipo == 's':
                            valor = shared_strings[int(valor)] if valor.isdigit() and int(valor) < len(shared_strings) else ''
                valores[indice] = valor
            if any(str(valor).strip() for valor in valores):
                filas.append(valores)
        return filas


def datos_desde_filas(filas):
    if not filas:
        return []
    headers = []
    repeticiones = defaultdict(int)
    controles_repetidos = {
        'facturado_horas_manual': 'control_facturado_horas',
        'variable_productivo': 'control_variable_productivo',
        'total_facturado_informado': 'control_total_facturado',
    }
    for header in filas[0]:
        resuelto = resolver_header(header)
        repeticiones[resuelto] += 1
        if resuelto in controles_repetidos and repeticiones[resuelto] > 1:
            resuelto = controles_repetidos[resuelto]
        if normalizar_header(header) in ('penalizaciones por incumplimientos', 'penalizacion por incumplimientos'):
            resuelto = 'control_penalizaciones_bonos'
        headers.append(resuelto)
    datos = []
    for fila in filas[1:]:
        if not any(str(celda).strip() for celda in fila):
            continue
        item = {}
        for indice, valor in enumerate(fila):
            if indice < len(headers) and headers[indice]:
                if headers[indice] not in item:
                    item[headers[indice]] = valor.strip() if isinstance(valor, str) else valor
        datos.append(item)
    return datos


def detalle_conflicto_personal_mes(indice, item, existentes):
    detalle = detalle_conflicto_importacion(indice, item, existentes)
    detalle.update({
        'cliente': 'Personal (mes completo)',
        'gerente': 'Todos',
        'jefe_site': 'Todos',
        'campania': 'Todos los servicios',
        'subcampania': 'Todos los servicios',
        'tipo_negocio': '',
    })
    return detalle


def resolver_asignacion_importacion(item):
    """Completa gerente y jefe desde Datos Maestros, sin confiar en el archivo."""
    from app.models import _clave_nombre
    normalizar_identidad_campania(item)
    cliente = str(item.get('cliente') or '').strip()
    campania = str(item.get('campania') or '').strip()
    subcampania = str(item.get('subcampania') or '').strip()
    tipo_negocio = str(item.get('tipo_negocio') or '').strip()

    cliente_clave = normalizar_header(cliente)
    subcampania_clave = normalizar_header(subcampania)
    campania_clave = normalizar_header(campania)
    tipo_clave = normalizar_header(tipo_negocio)
    compactar = _clave_nombre
    cuenta_compacta = compactar(cliente)
    subcampania_partes = [parte.strip() for parte in re.split(r'\s*/\s*', subcampania) if parte.strip()]
    subclaves = {normalizar_header(subcampania), *(normalizar_header(p) for p in subcampania_partes)}
    subcompactas = {compactar(clave) for clave in subclaves}

    coincidencias_cuenta = []
    coincidencias_subcampania = []
    coincidencias_sub_exacta = []
    maestras_activas = AsignacionComercial.query.filter_by(activa=True).order_by(AsignacionComercial.id).all()
    for asignacion in maestras_activas:
        cliente_maestro = normalizar_header(asignacion.cliente)
        campania_maestra = normalizar_header(asignacion.campania)
        sub_maestra = normalizar_header(asignacion.subcampania)
        cuenta_coincide_servicio = (
            cliente_clave in (campania_maestra, sub_maestra)
            or cuenta_compacta in (compactar(campania_maestra), compactar(sub_maestra))
        )
        cuenta_coincide_cliente = (
            cliente_clave == cliente_maestro or cuenta_compacta == compactar(cliente_maestro)
        )
        sub_coincide = (
            campania_maestra in subclaves or sub_maestra in subclaves
            or compactar(campania_maestra) in subcompactas
            or compactar(sub_maestra) in subcompactas
        )
        if not (cuenta_coincide_servicio or sub_coincide or (cuenta_coincide_cliente and sub_coincide)):
            continue
        if campania_clave and campania_maestra != campania_clave and compactar(campania_maestra) != compactar(campania_clave):
            continue
        if tipo_clave and normalizar_header(asignacion.tipo_negocio) != tipo_clave:
            continue
        if sub_coincide:
            coincidencias_subcampania.append(asignacion)
        if sub_maestra == subcampania_clave or compactar(sub_maestra) == compactar(subcampania_clave):
            coincidencias_sub_exacta.append(asignacion)
        if cuenta_coincide_servicio:
            coincidencias_cuenta.append(asignacion)
    coincidencias = coincidencias_sub_exacta or coincidencias_subcampania or coincidencias_cuenta
    # Un mismo nombre de campaña puede pertenecer a distintos clientes. Si el
    # cliente informado existe entre los candidatos, no mezclar otras cuentas.
    del_cliente = [asignacion for asignacion in coincidencias
                   if compactar(asignacion.cliente) == cuenta_compacta]
    if del_cliente:
        coincidencias = del_cliente
    elif any(compactar(asignacion.cliente) == cuenta_compacta for asignacion in maestras_activas):
        # Una cuenta conocida no puede tomar por error la campaña de otra.
        coincidencias = []
    if '_es_next_gen_sin_horas' in item:
        mismo_circuito = [asignacion for asignacion in coincidencias
                          if bool(asignacion.es_next_gen) == bool(item['_es_next_gen_sin_horas'])]
        if mismo_circuito:
            coincidencias = mismo_circuito
    mes_objetivo = mes_valido(item.get('mes'))
    if mes_objetivo and coincidencias:
        vigentes = [
            asignacion for asignacion in coincidencias
            if (not asignacion.vigencia_desde or asignacion.vigencia_desde <= mes_objetivo)
            and (not asignacion.vigencia_hasta or mes_objetivo <= asignacion.vigencia_hasta)
        ]
        # Los períodos explícitos son la fuente de verdad. La compatibilidad con
        # maestros antiguos sin fechas se conserva cuando todavía no hay ninguno.
        if vigentes:
            coincidencias = vigentes
    if not coincidencias_subcampania and len(coincidencias) > 1:
        opciones = ', '.join(dict.fromkeys(a.subcampania for a in coincidencias))
        return None, (
            f'no existe en Datos Maestros la Sub campaña {subcampania} para {cliente}. '
            f'Opciones disponibles: {opciones}'
        )
    if len(coincidencias) > 1:
        # Si la única diferencia es el jefe, se trata como una vigencia histórica.
        firmas_sin_jefe = {
            (a.cliente, a.gerente, a.campania, a.subcampania, a.tipo_negocio, bool(a.es_next_gen))
            for a in coincidencias
        }
        if len(firmas_sin_jefe) == 1:
            historicos = Facturacion2026.query.filter(
                func.lower(Facturacion2026.cliente) == cliente.lower(),
                func.lower(Facturacion2026.subcampania) == subcampania.lower(),
                Facturacion2026.jefe_site.in_([a.jefe_site for a in coincidencias]),
            ).order_by(Facturacion2026.mes).all()
            por_mes = {}
            for registro in historicos:
                por_mes.setdefault(registro.mes, registro.jefe_site)
            if mes_objetivo and por_mes:
                meses_anteriores = [mes for mes in por_mes if mes <= mes_objetivo]
                mes_referencia = max(meses_anteriores) if meses_anteriores else min(por_mes)
                jefe_referencia = por_mes[mes_referencia]
                candidatas = [a for a in coincidencias if a.jefe_site == jefe_referencia]
                if len(candidatas) == 1:
                    coincidencias = candidatas

    if len(coincidencias) > 1:
        # Altas duplicadas con exactamente la misma clasificación son equivalentes.
        firmas = {
            (a.cliente, a.gerente, a.jefe_site, a.campania, a.subcampania, a.tipo_negocio, bool(a.es_next_gen))
            for a in coincidencias
        }
        if len(firmas) == 1:
            coincidencias = [coincidencias[0]]
    if len(coincidencias) == 1:
        asignacion = coincidencias[0]
        item.update({
            'cliente': asignacion.cliente,
            'gerente': asignacion.gerente,
            'jefe_site': asignacion.jefe_site,
            'campania': asignacion.campania,
            'subcampania': asignacion.subcampania,
            'tipo_negocio': asignacion.tipo_negocio,
            'es_next_gen': bool(asignacion.es_next_gen),
        })
        return asignacion, None

    identidad = f'{cliente or "(sin cuenta)"} / {subcampania or "(sin subcampaña)"}'
    if campania:
        identidad += f' / {campania}'
    if tipo_negocio:
        identidad += f' / {tipo_negocio}'
    if not coincidencias:
        maestras_cliente = [
            a for a in AsignacionComercial.query.filter_by(activa=True).all()
            if normalizar_header(a.cliente) == cliente_clave
        ]
        sugeridas = sorted(
            maestras_cliente,
            key=lambda a: SequenceMatcher(None, subcampania_clave, normalizar_header(a.subcampania)).ratio(),
            reverse=True,
        )[:3]
        sugerencia = ''
        if sugeridas:
            opciones = ', '.join(dict.fromkeys(a.subcampania for a in sugeridas))
            sugerencia = f'. Opciones cercanas: {opciones}'
        return None, f'no existe en Datos Maestros: {identidad}{sugerencia}'
    alternativas = '; '.join(
        f'{a.gerente} / {a.jefe_site}' + (f' / {a.tipo_negocio}' if a.tipo_negocio else '')
        for a in coincidencias[:5]
    )
    return None, f'hay {len(coincidencias)} coincidencias en Datos Maestros para {identidad}: {alternativas}. Informe Tipo de negocio o revise el maestro'


def aplicar_asignacion_a_fila(item, asignacion):
    item.update({
        'cliente': asignacion.cliente,
        'gerente': asignacion.gerente,
        'jefe_site': asignacion.jefe_site,
        'campania': asignacion.campania,
        'subcampania': asignacion.subcampania,
        'tipo_negocio': asignacion.tipo_negocio,
        'es_next_gen': bool(asignacion.es_next_gen),
    })


def resolver_personal_importacion_directa(item):
    """Resuelve o crea el maestro de Personal sin detener la carga masiva."""
    cliente_archivo = str(item.get('cliente') or '').strip()
    subcampania_archivo = str(item.get('subcampania') or '').strip()
    cliente_clave = normalizar_header(cliente_archivo)
    subcampania_clave = normalizar_header(subcampania_archivo)
    maestras_activas = AsignacionComercial.query.filter_by(activa=True).order_by(AsignacionComercial.id).all()
    candidatas = [
        asignacion for asignacion in maestras_activas
        if normalizar_header(asignacion.cliente) == cliente_clave
    ]
    exactas = [
        asignacion for asignacion in candidatas
        if normalizar_header(asignacion.subcampania) == subcampania_clave
        or normalizar_header(asignacion.campania) == subcampania_clave
    ]
    if not exactas:
        # El archivo operativo puede traer el servicio como Cuenta (por ejemplo,
        # "Personal Cobranzas"), aunque el maestro lo tenga bajo Cliente Personal.
        exactas = [
            asignacion for asignacion in maestras_activas
            if 'personal' in normalizar_header(asignacion.cliente)
            and (
                normalizar_header(asignacion.campania) in (cliente_clave, subcampania_clave)
                or normalizar_header(asignacion.subcampania) in (cliente_clave, subcampania_clave)
            )
        ]
    if exactas:
        # Un servicio puede existir en más de un grupo de Personal, por ejemplo
        # Capacitaciones en CX y Soporte. No elegir la primera alta al azar.
        tipo_archivo = normalizar_header(item.get('tipo_negocio') or '')
        if not tipo_archivo and cliente_clave in ('personal soporte', 'personal smb', 'personal cx'):
            tipo_archivo = cliente_clave
        if tipo_archivo:
            por_tipo = [a for a in exactas if normalizar_header(a.tipo_negocio) == tipo_archivo]
            if not por_tipo:
                return None, f'El servicio {subcampania_archivo} no tiene un alta en el grupo {item.get("tipo_negocio") or cliente_archivo}'
            exactas = por_tipo
        identidades = {(normalizar_header(a.tipo_negocio), normalizar_header(a.jefe_site)) for a in exactas}
        if len(identidades) > 1:
            return None, f'El servicio {subcampania_archivo} existe en varios grupos de Personal; informe el tipo de negocio'
        asignacion = exactas[0]
        if not asignacion.segmento:
            asignacion.segmento = segmento_inferido_asignacion(
                asignacion.cliente, asignacion.campania, subcampania_archivo, asignacion.tipo_negocio,
            )
    else:
        if not candidatas and 'personal' in cliente_clave:
            candidatas = [
                asignacion for asignacion in maestras_activas
                if 'personal' in normalizar_header(asignacion.cliente)
            ]
        if not candidatas:
            return None, f'No existe una estructura base en Datos Maestros para {cliente_archivo}'
        base = max(
            candidatas,
            key=lambda asignacion: SequenceMatcher(
                None,
                subcampania_clave,
                normalizar_header(asignacion.subcampania),
            ).ratio(),
        )
        asignacion, _ = obtener_o_crear_asignacion({
            'cliente': cliente_archivo,
            'gerente': base.gerente,
            'jefe_site': jefe_personal_por_servicio(
                cliente_archivo,
                subcampania_archivo,
                base.tipo_negocio,
            ),
            'campania': subcampania_archivo,
            'subcampania': subcampania_archivo,
            'tipo_negocio': base.tipo_negocio,
            'es_next_gen': False,
        })
        asignacion.segmento = segmento_inferido_asignacion(
            cliente_archivo, subcampania_archivo, base.tipo_negocio,
        )
    aplicar_asignacion_a_fila(item, asignacion)
    return asignacion, None


def opciones_maestro_para_fila(item):
    cuenta = str(item.get('cliente') or '').strip()
    subcampania = str(item.get('subcampania') or '').strip()
    cuenta_clave = normalizar_header(cuenta).replace(' ', '')
    sub_clave = normalizar_header(subcampania).replace(' ', '')
    maestras = AsignacionComercial.query.filter_by(activa=True).all()
    puntuadas = []
    for asignacion in maestras:
        campos = [asignacion.cliente, asignacion.campania, asignacion.subcampania]
        claves = [normalizar_header(valor).replace(' ', '') for valor in campos]
        puntaje = max(
            max(SequenceMatcher(None, cuenta_clave, clave).ratio() for clave in claves),
            max(SequenceMatcher(None, sub_clave, clave).ratio() for clave in claves),
        )
        if puntaje >= 0.45:
            puntuadas.append((puntaje, asignacion))
    puntuadas.sort(key=lambda par: (-par[0], par[1].id))
    return [
        {
            'id': asignacion.id,
            'label': asignacion.label,
            'cliente': asignacion.cliente,
            'campania': asignacion.campania,
            'subcampania': asignacion.subcampania,
            'gerente': asignacion.gerente,
            'jefe_site': asignacion.jefe_site,
        }
        for _, asignacion in puntuadas[:6]
    ]


def preparar_fila_migracion_facturacion(item):
    """Traduce el formato operativo reducido al modelo de facturación."""
    identificacion_original = ' '.join(str(item.get(campo) or '') for campo in ('cliente', 'campania', 'subcampania'))
    item['_importacion_directa_personal'] = 'personal' in normalizar_header(identificacion_original)
    item['mes'] = mes_valido(item.get('mes')) or item.get('mes')
    if not item.get('fecha'):
        item['fecha'] = date.today().isoformat()
    item.setdefault('horas_penalizadas', 0)
    item.setdefault('importe_fijo', None)
    item.setdefault('variable_objetivo', 0)
    item.setdefault('otros', 0)
    item.setdefault('tarifacion', 0)
    item.setdefault('netx_gen', 0)
    item.setdefault('valor_hora_objetivo', item.get('valor_hora'))

    es_next_gen_sin_horas = (
        parse_numero(item.get('netx_gen')) > 0
        and parse_numero(item.get('horas_objetivo')) == 0
        and parse_numero(item.get('horas_facturadas')) == 0
        and parse_numero(item.get('valor_hora')) == 0
    )
    item['_es_next_gen_sin_horas'] = es_next_gen_sin_horas
    if es_next_gen_sin_horas:
        item['es_next_gen'] = True
        item['tipo_jornada'] = 'NextGen'

    ajuste = parse_numero(item.get('ajuste_bono_penalizacion'))
    item['bonos'] = ajuste if ajuste > 0 else 0
    item['penalizaciones'] = ajuste if ajuste < 0 else 0

    if item.get('variable_productivo') in (None, ''):
        unidad = parse_numero(item.get('unidad'))
        porcentaje = parse_numero(item.get('porcentaje_variable'))
        item['variable_productivo'] = unidad * porcentaje / 100
    else:
        item['variable_productivo'] = parse_numero(item.get('variable_productivo'))


def validar_total_fila_migracion(item):
    informado = item.get('total_facturado_informado')
    if informado in (None, ''):
        return None
    if item.get('_importacion_directa_personal'):
        item['total_facturado_manual'] = parse_numero(informado)
        return None
    horas_netas = max(parse_numero(item.get('horas_facturadas')) - parse_numero(item.get('horas_penalizadas')), 0)
    facturado_horas = (
        parse_numero(item.get('facturado_horas_manual'))
        if item.get('facturado_horas_manual') not in (None, '')
        else horas_netas * parse_numero(item.get('valor_hora'))
    )
    calculado = (
        facturado_horas
        + parse_numero(item.get('tarifacion'))
        + parse_numero(item.get('bonos'))
        + parse_numero(item.get('variable_productivo'))
        - abs(parse_numero(item.get('penalizaciones')))
        + parse_numero(item.get('netx_gen'))
        + parse_numero(item.get('otros'))
    )
    total_informado = parse_numero(informado)
    if abs(calculado - total_informado) > 1:
        return f'Total Facturado informado {total_informado:.2f} no coincide con el calculado {calculado:.2f}'
    item['total_facturado_manual'] = total_informado
    return None


def validar_variable_fila_migracion(item):
    if item.get('unidad') in (None, '') or item.get('porcentaje_variable') in (None, ''):
        return None
    esperado = parse_numero(item.get('unidad')) * parse_numero(item.get('porcentaje_variable')) / 100
    informado = parse_numero(item.get('variable_productivo'))
    if abs(esperado - informado) > 1:
        return f'Variable productivo {informado:.2f} no coincide con Unidad × % Variable ({esperado:.2f})'
    return None


def guardar_porcentaje_variable_importado(item):
    if item.get('porcentaje_variable') in (None, ''):
        return
    mes = mes_valido(item.get('mes'))
    porcentaje = parse_numero(item.get('porcentaje_variable'))
    registro = VariableCampania.query.filter_by(
        cliente=item['cliente'], campania=item['campania'], mes=mes
    ).first()
    if not registro:
        registro = VariableCampania(
            cliente=item['cliente'], campania=item['campania'], mes=mes,
            year=int(mes[:4]), site=item.get('gerente'), porcentaje=porcentaje,
        )
        db.session.add(registro)
    else:
        registro.site = item.get('gerente')
        registro.porcentaje = porcentaje


def valores_request(nombre):
    valores = request.args.getlist(nombre)
    if not valores:
        valor = request.args.get(nombre)
        valores = valor.split(',') if valor else []
    valores = [valor.strip() for valor in valores if valor and valor.strip()]
    if not valores:
        return None
    return valores if len(valores) > 1 else valores[0]


def filtros_request():
    return {
        'year': valores_request('year'),
        'mes': valores_request('mes'),
        'cliente': valores_request('cliente'),
        'gerente': valores_request('gerente'),
        'jefe_site': valores_request('jefe_site'),
        'campania': valores_request('campania'),
        'subcampania': valores_request('subcampania'),
        'tipo_negocio': valores_request('tipo_negocio'),
    }


def opciones_filtro(filtros, campo):
    filtros_base = dict(filtros)
    filtros_base[campo] = None
    registros = aplicar_filtros(Facturacion2026.query, **filtros_base).all()
    if campo == 'year':
        return sorted({registro.mes[:4] for registro in registros if registro.mes and len(registro.mes) >= 4})
    valores = {
        getattr(registro, campo)
        for registro in registros
        if getattr(registro, campo, None)
    }
    # Los gerentes se administran en Datos Maestros y deben poder elegirse antes
    # de que exista su primera facturación (por ejemplo, "Sin gerencia").
    usuario = usuario_actual()
    if campo == 'gerente' and (not usuario or usuario.puede_acceder('facturacion_total')):
        valores.update(
            gerente for (gerente,) in AsignacionComercial.query.with_entities(
                AsignacionComercial.gerente
            ).filter(AsignacionComercial.activa.is_(True)).distinct().all()
            if gerente
        )
    return sorted(valores)


def asignaciones_maestras_filtradas(filtros):
    """Aplica los filtros dimensionales a Datos Maestros (sin período)."""
    query = AsignacionComercial.query.filter(AsignacionComercial.activa.is_(True))
    usuario = usuario_actual()
    if usuario and not usuario.puede_acceder('facturacion_total'):
        if usuario.gerente_asignado:
            query = query.filter(func.lower(AsignacionComercial.gerente) == usuario.gerente_asignado.lower())
        elif usuario.jefe_site_asignado:
            query = query.filter(func.lower(AsignacionComercial.jefe_site) == usuario.jefe_site_asignado.lower())
    for clave, columna in (
        ('cliente', AsignacionComercial.cliente), ('gerente', AsignacionComercial.gerente),
        ('jefe_site', AsignacionComercial.jefe_site), ('campania', AsignacionComercial.campania),
        ('subcampania', AsignacionComercial.subcampania),
        ('tipo_negocio', AsignacionComercial.tipo_negocio),
    ):
        valor = filtros.get(clave)
        if valor:
            query = filtrar_valores_exactos(query, columna, valor)
    return query.all()


def filtros_comparativo_request():
    return {
        **filtros_request(),
        'horas_objetivo_min': numero_request('horas_objetivo_min'),
        'horas_objetivo_max': numero_request('horas_objetivo_max'),
        'horas_facturadas_min': numero_request('horas_facturadas_min'),
        'horas_facturadas_max': numero_request('horas_facturadas_max'),
    }


def registros_filtrados():
    filtros = filtros_request()
    return aplicar_filtros(Facturacion2026.query, **filtros).all()


def filtros_asignacion(asignacion):
    return {
        'cliente': asignacion.cliente,
        'gerente': asignacion.gerente,
        'jefe_site': asignacion.jefe_site,
        'campania': asignacion.campania,
        'subcampania': asignacion.subcampania,
        'tipo_negocio': asignacion.tipo_negocio,
    }


def inferir_grupo_facturacion(cliente, campania=None):
    """Mantiene los grupos históricos y permite sobrescribirlos en Datos Maestros."""
    nombre = normalizar_header(cliente)
    servicio = normalizar_header(campania)
    if nombre.startswith('personal') or servicio.startswith('personal'):
        return 'Personal'
    if servicio in ('santander getnet', 'santander getnet onboarding'):
        return 'Getnet'
    if nombre in ('santander getnet', 'santander getnet onboarding') and not servicio:
        return 'Getnet'
    if nombre.startswith('santander') or servicio.startswith('santander'):
        return 'Santander'
    return None


def query_por_asignacion(asignacion):
    return Facturacion2026.query.filter_by(**filtros_asignacion(asignacion))


def obtener_o_crear_asignacion(campos):
    asignacion = AsignacionComercial.query.filter_by(**campos).first()
    if asignacion:
        asignacion.activa = True
        if not asignacion.segmento:
            asignacion.segmento = segmento_inferido_asignacion(
                asignacion.cliente, asignacion.campania, asignacion.subcampania, asignacion.tipo_negocio,
            )
        if not asignacion.grupo_facturacion:
            asignacion.grupo_facturacion = inferir_grupo_facturacion(asignacion.cliente, asignacion.campania)
        if not asignacion.campania_id:
            asignacion.campania_catalogo = obtener_o_crear_campania(campos['cliente'], campos['campania'])
        return asignacion, False
    campania = obtener_o_crear_campania(campos['cliente'], campos['campania'])
    asignacion = AsignacionComercial(
        **campos,
        campania_catalogo=campania,
        segmento=segmento_inferido_asignacion(
            campos.get('cliente'), campos.get('campania'), campos.get('subcampania'), campos.get('tipo_negocio'),
        ),
        grupo_facturacion=inferir_grupo_facturacion(campos.get('cliente'), campos.get('campania')),
    )
    db.session.add(asignacion)
    db.session.flush()
    return asignacion, True


def obtener_o_crear_campania(cliente, nombre):
    """Devuelve el ID canónico para la combinación cliente + campaña."""
    cliente, nombre = canonizar_cliente_campania(cliente, nombre_campania_canonico(nombre))
    campania = Campania.query.filter_by(cliente=cliente, nombre=nombre).first()
    if campania:
        campania.activa = True
        return campania
    campania = Campania(cliente=cliente, nombre=nombre, activa=True)
    db.session.add(campania)
    db.session.flush()
    return campania


TIPOS_JUSTIFICACION = {
    'bonos': 'Bonos',
    'penalizaciones': 'Penalizaciones',
    'otros': 'Otros',
}


def normalizar_importe_ajuste(tipo, importe):
    valor = parse_numero(importe)
    if tipo == 'penalizaciones':
        return -abs(valor) if valor else 0
    return valor


def normalizar_justificaciones(data):
    items = data.get('justificaciones') or []
    salida = []
    for item in items:
        tipo = str(item.get('tipo', '')).strip()
        descripcion = str(item.get('descripcion', '')).strip()
        cantidad = parse_numero(item.get('cantidad')) if item.get('cantidad') not in (None, '') else 0
        precio = parse_numero(item.get('precio')) if item.get('precio') not in (None, '') else 0
        importe_base = parse_numero(item.get('importe')) if item.get('importe') not in (None, '') else cantidad * precio
        importe = normalizar_importe_ajuste(tipo, importe_base)
        if not tipo and not descripcion and cantidad == 0 and precio == 0 and importe == 0:
            continue
        salida.append({
            'tipo': tipo,
            'descripcion': descripcion,
            'cantidad': cantidad,
            'precio': precio,
            'importe': importe,
        })
    return salida


def validar_justificaciones(data):
    errores = []
    items = normalizar_justificaciones(data)
    if 'justificaciones' not in data and not items:
        return errores
    totales = {tipo: 0 for tipo in TIPOS_JUSTIFICACION}
    if not items:
        for tipo, label in TIPOS_JUSTIFICACION.items():
            if abs(normalizar_importe_ajuste(tipo, data.get(tipo))) > 0:
                errores.append(f'{label} requiere al menos una justificacion')
        return errores

    for indice, item in enumerate(items, start=1):
        if item['tipo'] not in TIPOS_JUSTIFICACION:
            errores.append(f'Justificacion {indice}: tipo invalido')
            continue
        if item['cantidad'] <= 0:
            errores.append(f'Justificacion {indice}: la cantidad debe ser mayor a 0')
        if item['tipo'] == 'otros':
            if item['precio'] == 0:
                errores.append(f'Justificacion {indice}: el precio debe ser distinto de 0')
        elif item['precio'] <= 0:
            errores.append(f'Justificacion {indice}: el precio debe ser mayor a 0')
        importe_absoluto = abs(item['importe'])
        if importe_absoluto <= 0:
            errores.append(f'Justificacion {indice}: el importe debe ser mayor a 0')
        importe_esperado = item['cantidad'] * item['precio']
        if item['tipo'] == 'penalizaciones':
            importe_esperado = -abs(importe_esperado)
        if abs(item['importe'] - importe_esperado) > 0.01:
            errores.append(f'Justificacion {indice}: el importe debe coincidir con cantidad por precio')
        if not item['descripcion']:
            errores.append(f'Justificacion {indice}: la descripcion es obligatoria')
        totales[item['tipo']] += item['importe']

    for tipo, label in TIPOS_JUSTIFICACION.items():
        valor_campo = normalizar_importe_ajuste(tipo, data.get(tipo))
        if abs(valor_campo) > 0 and totales[tipo] == 0:
            errores.append(f'{label} requiere al menos una justificacion')
        if abs(totales[tipo] - valor_campo) > 0.01:
            errores.append(f'La suma de justificaciones de {label} debe coincidir con el importe cargado')

    return errores


def guardar_justificaciones(registro, data):
    registro.justificaciones.clear()
    for item in normalizar_justificaciones(data):
        registro.justificaciones.append(JustificacionAjuste(
            tipo=item['tipo'],
            cantidad=item['cantidad'],
            precio=item['precio'],
            importe=item['importe'],
            descripcion=item['descripcion'],
        ))


def resumen_registros(registros):
    total_real = sum(r.total_real for r in registros)
    total_teorico = sum(r.total_teorico for r in registros)
    facturado_horas = sum(r.facturado_horas for r in registros)
    objetivo_horas = sum(r.objetivo_facturacion_horas for r in registros)
    desvio_facturacion = facturado_horas - objetivo_horas
    desvio = total_real - total_teorico
    porcentaje = (total_real / total_teorico * 100) if total_teorico > 0 else 0
    porcentaje_facturacion = (facturado_horas / objetivo_horas * 100) if objetivo_horas > 0 else 0
    return {
        'horas_objetivo': round(sum(r.horas_objetivo for r in registros), 2),
        'horas_facturadas': round(sum(r.horas_facturadas for r in registros), 2),
        'horas_penalizadas': round(sum(r.horas_penalizadas or 0 for r in registros), 2),
        'bonos': round(sum(r.bonos or 0 for r in registros), 2),
        'variable_objetivo': round(sum(r.variable_objetivo or 0 for r in registros), 2),
        'variable_productivo': round(sum(r.variable_productivo_calculo for r in registros), 2),
        'penalizaciones': round(sum(r.penalizaciones_incumplimientos for r in registros), 2),
        'netx_gen': round(sum(r.netx_gen or 0 for r in registros), 2),
        'otros': round(sum(r.otros or 0 for r in registros), 2),
        'tarifacion': round(sum(r.tarifacion or 0 for r in registros), 2),
        'facturado_horas': round(facturado_horas, 2),
        'objetivo_facturacion_horas': round(objetivo_horas, 2),
        'desvio_facturacion': round(desvio_facturacion, 2),
        'porcentaje_cumplimiento_facturacion': round(porcentaje_facturacion, 2),
        'total_real': round(total_real, 2),
        'total_teorico': round(total_teorico, 2),
        'desvio': round(desvio, 2),
        'porcentaje_cumplimiento': round(porcentaje, 2)
    }


def metricas_valor_hora(registros):
    """Replica el bloque VH del Excel sobre los importes agregados.

    VH objetivo = Total Obj / Horas Objetivo.
    VH realizado = Total Real / Horas Realizadas.
    % VH = VH realizado / VH objetivo.

    Los valores se redondean antes de calcular el porcentaje para que la
    división de los dos importes visibles en la matriz reproduzca exactamente
    el porcentaje informado.
    """
    horas_objetivo = sum(r.horas_objetivo or 0 for r in registros)
    horas_realizadas = sum(r.horas_facturadas or 0 for r in registros)
    importe_objetivo = sum(r.total_teorico for r in registros)
    importe_realizado = sum(r.total_comparable for r in registros)
    valor_hora_objetivo = round(
        importe_objetivo / horas_objetivo if horas_objetivo != 0 else 0,
        2,
    )
    valor_hora_realizado = round(
        importe_realizado / horas_realizadas if horas_realizadas != 0 else 0,
        2,
    )
    porcentaje_valor_hora = round(
        valor_hora_realizado / valor_hora_objetivo * 100
        if valor_hora_objetivo != 0 else 0,
        2,
    )
    return valor_hora_objetivo, valor_hora_realizado, porcentaje_valor_hora


def resumen_dashboard(registros):
    registros_con_objetivo = [r for r in registros if not r.es_next_gen]
    resumen = resumen_registros(registros_con_objetivo)
    # Los conceptos independientes siguen informándose con la base completa.
    resumen['netx_gen'] = round(sum(r.netx_gen or 0 for r in registros), 2)
    resumen['otros'] = round(sum(r.otros or 0 for r in registros), 2)
    resumen['tarifacion'] = round(sum(r.tarifacion or 0 for r in registros), 2)
    total_facturado = sum(r.total_dashboard for r in registros)
    # Fórmula de la hoja RESUMEN: el alcance y el desvío comparan únicamente
    # Facturado Horas + Variable Productivo + Penalizaciones/Bonos contra el
    # objetivo. Next Gen, tarifación y otros integran Total Facturado, pero no
    # alteran este control comparable.
    total_comparable = sum(
        r.facturado_horas
        + r.variable_productivo_calculo
        + r.facturado_bono
        + r.penalizaciones_incumplimientos
        for r in registros_con_objetivo
    )
    total_teorico = sum(r.total_teorico for r in registros_con_objetivo)
    desvio = total_comparable - total_teorico
    porcentaje = (total_comparable / total_teorico * 100) if total_teorico > 0 else 0
    horas_objetivo = sum(r.horas_objetivo or 0 for r in registros)
    horas_facturadas = sum(r.horas_facturadas or 0 for r in registros)
    horas_penalizadas = sum(r.horas_penalizadas or 0 for r in registros)
    objetivo_bono = sum(r.objetivo_facturacion_bono for r in registros)
    facturado_bono = sum(r.facturado_bono for r in registros)
    _, _, porcentaje_valor_hora = metricas_valor_hora(registros_con_objetivo)
    return {
        **resumen,
        'total_facturado': round(total_facturado, 2),
        'total_real': round(total_facturado, 2),
        'total_teorico': round(total_teorico, 2),
        'desvio': round(desvio, 2),
        'porcentaje_cumplimiento': round(porcentaje, 2),
        'porcentaje_cumplimiento_horas': round((horas_facturadas / horas_objetivo * 100) if horas_objetivo > 0 else 0, 2),
        'porcentaje_cumplimiento_horas_adh': round(((horas_facturadas - horas_penalizadas) / horas_objetivo * 100) if horas_objetivo > 0 else 0, 2),
        'porcentaje_valor_hora': porcentaje_valor_hora,
        'porcentaje_bono': round((facturado_bono / objetivo_bono * 100) if objetivo_bono > 0 else 0, 2),
        'porcentaje_cumplimiento_facturacion': round(porcentaje, 2),
    }


MESES_MATRIZ = [
    ('01', 'ene'),
    ('02', 'feb'),
    ('03', 'mar'),
    ('04', 'abr'),
    ('05', 'may'),
    ('06', 'jun'),
    ('07', 'jul'),
    ('08', 'ago'),
    ('09', 'sep'),
    ('10', 'oct'),
    ('11', 'nov'),
    ('12', 'dic'),
]


MESES_PROYECCION = [
    ('01', 'ene'),
    ('02', 'feb'),
    ('03', 'mar'),
    ('04', 'abr'),
    ('05', 'may'),
    ('06', 'jun'),
    ('07', 'jul'),
    ('08', 'ago'),
    ('09', 'sep'),
    ('10', 'oct'),
    ('11', 'nov'),
    ('12', 'dic'),
]


def opciones_meses_proyeccion(year):
    return [
        {
            'value': f'{year}-{numero}',
            'label': f'{label}-{str(year)[-2:]}',
        }
        for numero, label in MESES_PROYECCION
    ]


def etiqueta_mes_proyeccion(mes):
    try:
        year, numero = str(mes).split('-', 1)
    except ValueError:
        return str(mes)
    labels = dict(MESES_PROYECCION)
    return f"{labels.get(numero, numero)}-{year[-2:]}"


def meses_proyeccion_desde(mes):
    mes_normalizado = mes_valido(mes)
    if not mes_normalizado:
        return []
    year = int(mes_normalizado[:4])
    mes_inicio = int(mes_normalizado[-2:])
    return [
        f'{year}-{numero}'
        for numero, _ in MESES_PROYECCION
        if int(numero) >= mes_inicio
    ]


CARGAS_SEMANALES_PROYECCION = (
    'L a V',
    'L a V + S',
    'S + D + F',
    'S',
    'D',
    'F',
    'L a V +S+D+F',
)


def normalizar_carga_semanal(value):
    value = ' '.join(str(value or '').strip().split())
    alias = {
        'L a V +S': 'L a V + S',
        'S+D+F': 'S + D + F',
        'L a V + S+D+F': 'L a V +S+D+F',
        'L a V + S + D + F': 'L a V +S+D+F',
    }
    value = alias.get(value, value)
    return value if value in CARGAS_SEMANALES_PROYECCION else 'L a V'


def fechas_feriadas_activas(year):
    return {
        feriado.fecha
        for feriado in FeriadoOperativo.query.filter_by(year=year, activo=True).all()
        if feriado.fecha
    }


def calcular_dias_objetivo(year, mes_numero, carga_semanal, feriados=None):
    carga = normalizar_carga_semanal(carga_semanal)
    feriados = feriados if feriados is not None else fechas_feriadas_activas(year)
    _, ultimo_dia = calendar.monthrange(year, mes_numero)
    dias = 0
    for dia in range(1, ultimo_dia + 1):
        fecha = date(year, mes_numero, dia)
        weekday = fecha.weekday()
        es_feriado = fecha in feriados
        cuenta = False
        if carga == 'L a V':
            cuenta = weekday < 5 and not es_feriado
        elif carga == 'L a V + S':
            cuenta = weekday < 6 and not es_feriado
        elif carga == 'S + D + F':
            cuenta = weekday in (5, 6) or es_feriado
        elif carga == 'S':
            cuenta = weekday == 5 and not es_feriado
        elif carga == 'D':
            cuenta = weekday == 6 and not es_feriado
        elif carga == 'F':
            cuenta = es_feriado
        elif carga == 'L a V +S+D+F':
            cuenta = True
        if cuenta:
            dias += 1
    return dias


SERVICIOS_PERSONAL = ('Personal CX', 'Personal', 'Personal Soporte', 'Personal SMB')

SITES_NEXT_GEN_ORIGINALES = {
    normalizar_header('Johnson & Johnson'): 'Gerencia Multicampaña',
    normalizar_header('Mirgor'): 'Gerencia Multicampaña',
    normalizar_header('Mirgor BBTI'): 'Gerencia Multicampaña',
    normalizar_header('OpenPay'): 'Gerencia Multicampaña',
    normalizar_header('Supervielle Seguros'): 'Gerencia Multicampaña',
    normalizar_header('Yamaha'): 'Gerencia Multicampaña',
    normalizar_header('Bi Bank'): 'Gerencia Multicampaña',
    normalizar_header('Santander Consumer'): 'Mariano Quesada',
    normalizar_header('APM - TERMINAL 4'): 'N/A',
    normalizar_header('Banco Credicoop'): 'N/A',
    normalizar_header('Almundo'): 'N/A',
    normalizar_header('BAPRO'): 'N/A',
    normalizar_header('ANDREANI'): 'N/A',
}


def site_original_next_gen(cliente, campania, fallback='Sin site'):
    return (
        SITES_NEXT_GEN_ORIGINALES.get(normalizar_header(campania))
        or SITES_NEXT_GEN_ORIGINALES.get(normalizar_header(cliente))
        or fallback
    )


def buscar_proyeccion_plp(tipo_plp, campania, mes):
    """Encuentra una campaña PLP aunque Excel cambie acentos o traiga texto dañado."""
    candidatas = ProyeccionMatriz.query.filter_by(cliente='Personal', mes=mes).filter(
        ProyeccionMatriz.tipo_plp == tipo_plp,
    ).all()
    clave_buscada = ''.join(caracter for caracter in normalizar_header(campania) if caracter.isalnum())
    for candidata in candidatas:
        clave_candidata = ''.join(
            caracter for caracter in normalizar_header(candidata.campania) if caracter.isalnum()
        )
        if clave_candidata == clave_buscada:
            return candidata

    mejor = None
    mejor_ratio = 0
    for candidata in candidatas:
        if '\ufffd' not in str(candidata.campania or '') and '\ufffd' not in str(campania or ''):
            continue
        clave_candidata = ''.join(
            caracter for caracter in normalizar_header(candidata.campania) if caracter.isalnum()
        )
        ratio = SequenceMatcher(None, clave_buscada, clave_candidata).ratio()
        if ratio > mejor_ratio:
            mejor, mejor_ratio = candidata, ratio
    return mejor if mejor_ratio >= 0.88 else None


def servicio_personal_identificado(cliente, campania, tipo_plp=None):
    por_nombre = {normalizar_header(nombre): nombre for nombre in SERVICIOS_PERSONAL}
    return por_nombre.get(normalizar_header(tipo_plp)) or por_nombre.get(normalizar_header(campania)) or por_nombre.get(normalizar_header(cliente))


def distribucion_personal(cliente, campania, mes, tipo_plp=None):
    servicio = servicio_personal_identificado(cliente, campania, tipo_plp)
    if not servicio:
        return None
    exacta = PersonalDistribucionHoras.query.filter_by(servicio=servicio, mes=mes).first()
    if exacta:
        return exacta
    try:
        year, numero_mes = int(mes[:4]), mes[-2:]
    except (TypeError, ValueError):
        return None
    return PersonalDistribucionHoras.query.filter(
        PersonalDistribucionHoras.servicio == servicio,
        PersonalDistribucionHoras.year < year,
        PersonalDistribucionHoras.mes.like(f'%-{numero_mes}'),
    ).order_by(PersonalDistribucionHoras.year.desc()).first()


def mes_plp_importado(valor, year):
    directo = mes_valido(str(valor or '').strip())
    if directo:
        return directo
    texto = normalizar_header(valor).replace('_', '-').replace('/', '-').replace(' ', '-')
    partes = [parte for parte in texto.split('-') if parte]
    if len(partes) < 2:
        return None
    meses_por_nombre = {normalizar_header(label): numero for numero, label in MESES_PROYECCION}
    numero = meses_por_nombre.get(partes[0][:3])
    if not numero:
        return None
    try:
        year_valor = int(partes[-1])
    except ValueError:
        return None
    if year_valor < 100:
        year_valor += 2000
    return f'{year_valor}-{numero}' if year_valor == year else None


def sincronizar_jornadas_proyeccion(proyeccion, jornadas):
    """Actualiza jornadas sin regenerar sus claves cuando no cambió el cálculo."""
    actuales = list(proyeccion.jornadas)
    campos = (
        'dotacion_requerida', 'carga_semanal', 'carga_horaria',
        'dias_objetivo', 'horas_requeridas',
    )
    for indice, valores in enumerate(jornadas):
        if indice < len(actuales):
            jornada = actuales[indice]
        else:
            jornada = ProyeccionMatrizJornada()
            proyeccion.jornadas.append(jornada)
        for campo in campos:
            setattr(jornada, campo, valores.get(campo))
    for jornada in actuales[len(jornadas):]:
        proyeccion.jornadas.remove(jornada)


def aplicar_calculo_proyeccion(proyeccion, valores, mes, feriados=None):
    year = int(mes[:4])
    mes_numero = int(mes[-2:])
    # Algunas filas del Excel calculan horas por jornada y otras las toman de
    # hojas auxiliares (Personal/Naturgy). En estas últimas el calendario
    # recalcula la dotación, pero conserva el total de horas de origen.
    horas_carga_manual = bool(valores.get('horas_carga_manual'))
    jornadas = [] if horas_carga_manual else (valores.get('jornadas') or [{
        'dotacion_requerida': valores.get('dotacion_requerida') or 0,
        'carga_semanal': valores.get('carga_semanal'),
        'carga_horaria': valores.get('carga_horaria') or 0,
    }])
    jornadas_calculadas = []
    dotacion_total = 0
    horas_total = 0
    dias_objetivo_total = 0
    carga_semanal_resumen = normalizar_carga_semanal(jornadas[0].get('carga_semanal') if jornadas else None)
    carga_horaria_resumen = jornadas[0].get('carga_horaria') if jornadas else 0
    dias_objetivo_manual = valores.get('dias_objetivo_manual')
    horas_requeridas_override = valores.get('horas_requeridas_override')

    if horas_carga_manual:
        horas_manual = valores.get('horas_requeridas_manual') or 0
        porcentaje_cumplimiento_manual = valores.get('porcentaje_cumplimiento') or 0
        horas_finales = horas_manual * porcentaje_cumplimiento_manual / 100
        carga_semanal_resumen = normalizar_carga_semanal(valores.get('carga_semanal_plp') or 'L a V')
        carga_horaria_resumen = valores.get('carga_horaria_plp') or 6
        dias_laborales = calcular_dias_objetivo(year, mes_numero, carga_semanal_resumen, feriados)
        dotacion_calculada = horas_finales / dias_laborales / carga_horaria_resumen if dias_laborales else 0
        dotacion_total = dotacion_calculada
        horas_total = horas_manual
        dias_objetivo_total = dias_laborales
        jornadas_calculadas.append({
            'dotacion_requerida': dotacion_calculada,
            'carga_semanal': carga_semanal_resumen,
            'carga_horaria': carga_horaria_resumen,
            'dias_objetivo': dias_laborales,
            'horas_requeridas': horas_manual,
        })

    for jornada in jornadas:
        dotacion = jornada.get('dotacion_requerida') or 0
        carga_semanal = normalizar_carga_semanal(jornada.get('carga_semanal'))
        carga_horaria = jornada.get('carga_horaria') or 0
        dias_objetivo = dias_objetivo_manual if dias_objetivo_manual is not None else calcular_dias_objetivo(year, mes_numero, carga_semanal, feriados)
        horas_requeridas = dotacion * dias_objetivo * carga_horaria
        dotacion_total += dotacion
        horas_total += horas_requeridas
        dias_objetivo_total = max(dias_objetivo_total, dias_objetivo)
        jornadas_calculadas.append({
            'dotacion_requerida': dotacion,
            'carga_semanal': carga_semanal,
            'carga_horaria': carga_horaria,
            'dias_objetivo': dias_objetivo,
            'horas_requeridas': horas_requeridas,
        })

    if not horas_carga_manual and horas_requeridas_override is not None:
        horas_total = horas_requeridas_override

    proyeccion.cliente = valores['cliente']
    proyeccion.campania = valores['campania']
    proyeccion.year = year
    proyeccion.mes = mes
    proyeccion.dotacion_requerida = dotacion_total
    proyeccion.carga_semanal = carga_semanal_resumen
    proyeccion.carga_horaria = carga_horaria_resumen or 0
    proyeccion.dias_objetivo = dias_objetivo_total
    proyeccion.horas_requeridas = horas_total
    proyeccion.porcentaje_cumplimiento = valores.get('porcentaje_cumplimiento') or 0
    proyeccion.tipo_plp = valores.get('tipo_plp') or None
    proyeccion.horas_carga_manual = horas_carga_manual
    proyeccion.dias_objetivo_manual = None if horas_carga_manual else dias_objetivo_manual
    proyeccion.horas_requeridas_manual = None if horas_carga_manual else horas_requeridas_override
    distribucion = distribucion_personal(valores['cliente'], valores['campania'], mes, proyeccion.tipo_plp)
    proyeccion.tiene_nocturnidad = bool(distribucion and distribucion.porcentaje_nocturno > 0)
    proyeccion.porcentaje_nocturnidad = distribucion.porcentaje_nocturno if distribucion else 0
    sincronizar_jornadas_proyeccion(proyeccion, jornadas_calculadas)
    return proyeccion


def recalcular_proyecciones_mes(year, mes_numero):
    mes = f'{year}-{mes_numero:02d}'
    feriados = fechas_feriadas_activas(year)
    proyecciones = ProyeccionMatriz.query.filter_by(mes=mes).all()
    for proyeccion in proyecciones:
        jornadas = [jornada.to_dict() for jornada in proyeccion.jornadas]
        if not jornadas:
            carga_horaria = proyeccion.carga_horaria or 0
            if carga_horaria <= 0 and (proyeccion.horas_requeridas or 0) > 0 and (proyeccion.dotacion_requerida or 0) > 0:
                dias_base = proyeccion.dias_objetivo or calcular_dias_objetivo(year, mes_numero, proyeccion.carga_semanal or 'L a V', feriados)
                if dias_base > 0:
                    carga_horaria = proyeccion.horas_requeridas / ((proyeccion.dotacion_requerida or 0) * dias_base)
            jornadas = [{
                'dotacion_requerida': proyeccion.dotacion_requerida,
                'carga_semanal': proyeccion.carga_semanal,
                'carga_horaria': carga_horaria,
            }]
        valores = {
            'cliente': proyeccion.cliente,
            'campania': proyeccion.campania,
            'jornadas': jornadas,
            'porcentaje_cumplimiento': proyeccion.porcentaje_cumplimiento,
            'tiene_nocturnidad': proyeccion.tiene_nocturnidad,
            'porcentaje_nocturnidad': proyeccion.porcentaje_nocturnidad,
            'tipo_plp': proyeccion.tipo_plp,
            'horas_carga_manual': proyeccion.horas_carga_manual,
            'horas_requeridas_manual': proyeccion.horas_requeridas,
            'carga_semanal_plp': proyeccion.carga_semanal,
            'carga_horaria_plp': proyeccion.carga_horaria,
            'dias_objetivo_manual': proyeccion.dias_objetivo_manual,
            'horas_requeridas_override': proyeccion.horas_requeridas_manual,
        }
        aplicar_calculo_proyeccion(proyeccion, valores, mes, feriados)
    return len(proyecciones)


def recalcular_proyecciones_plp_year(year):
    meses = [item['value'] for item in opciones_meses_proyeccion(year)]
    proyecciones = ProyeccionMatriz.query.filter(
        ProyeccionMatriz.mes.in_(meses),
        ProyeccionMatriz.tipo_plp.isnot(None),
        ProyeccionMatriz.tipo_plp != '',
    ).all()
    feriados = fechas_feriadas_activas(year)
    for proyeccion in proyecciones:
        aplicar_calculo_proyeccion(proyeccion, {
            'cliente': 'Personal',
            'campania': proyeccion.campania,
            'tipo_plp': proyeccion.tipo_plp,
            'horas_carga_manual': True,
            'horas_requeridas_manual': proyeccion.horas_requeridas,
            'carga_semanal_plp': proyeccion.carga_semanal,
            'carga_horaria_plp': proyeccion.carga_horaria,
            'porcentaje_cumplimiento': proyeccion.porcentaje_cumplimiento,
            'jornadas': [],
        }, proyeccion.mes, feriados)
    return len(proyecciones)


def snapshot_proyeccion(proyeccion):
    if not proyeccion:
        return None
    return proyeccion.to_dict()


def buscar_proyeccion_snapshot(snapshot):
    if not snapshot:
        return None
    proyeccion_id = snapshot.get('id')
    if proyeccion_id:
        encontrada = ProyeccionMatriz.query.get(proyeccion_id)
        if encontrada:
            return encontrada
    return ProyeccionMatriz.query.filter_by(
        cliente=snapshot.get('cliente'),
        campania=snapshot.get('campania'),
        mes=snapshot.get('mes'),
    ).first()


def restaurar_proyeccion_snapshot(proyeccion, snapshot):
    proyeccion.cliente = snapshot.get('cliente') or ''
    proyeccion.campania = snapshot.get('campania') or ''
    proyeccion.year = int(snapshot.get('year') or str(snapshot.get('mes', '0'))[:4] or 0)
    proyeccion.mes = snapshot.get('mes') or ''
    proyeccion.dotacion_requerida = snapshot.get('dotacion_requerida') or 0
    proyeccion.carga_semanal = normalizar_carga_semanal(snapshot.get('carga_semanal'))
    proyeccion.carga_horaria = snapshot.get('carga_horaria') or 0
    proyeccion.dias_objetivo = snapshot.get('dias_objetivo') or 0
    proyeccion.horas_requeridas = snapshot.get('horas_requeridas') or 0
    proyeccion.porcentaje_cumplimiento = snapshot.get('porcentaje_cumplimiento') or 0
    proyeccion.tiene_nocturnidad = bool(snapshot.get('tiene_nocturnidad'))
    proyeccion.porcentaje_nocturnidad = snapshot.get('porcentaje_nocturnidad') or 0
    proyeccion.tipo_plp = snapshot.get('tipo_plp') or None
    proyeccion.horas_carga_manual = bool(snapshot.get('horas_carga_manual'))
    proyeccion.dias_objetivo_manual = snapshot.get('dias_objetivo_manual')
    proyeccion.horas_requeridas_manual = snapshot.get('horas_requeridas_manual')
    proyeccion.jornadas = [
        ProyeccionMatrizJornada(
            dotacion_requerida=jornada.get('dotacion_requerida') or 0,
            carga_semanal=normalizar_carga_semanal(jornada.get('carga_semanal')),
            carga_horaria=jornada.get('carga_horaria') or 0,
            dias_objetivo=jornada.get('dias_objetivo') or 0,
            horas_requeridas=jornada.get('horas_requeridas') or 0,
        )
        for jornada in snapshot.get('jornadas', [])
    ]


def buscar_precio_snapshot(snapshot):
    if not snapshot:
        return None
    precio_id = snapshot.get('id')
    if precio_id:
        encontrada = ProyeccionPrecio.query.get(precio_id)
        if encontrada:
            return encontrada
    return ProyeccionPrecio.query.filter_by(
        cliente=snapshot.get('cliente'),
        campania=snapshot.get('campania'),
        mes=snapshot.get('mes'),
    ).first()


def restaurar_precio_snapshot(precio, snapshot):
    precio.site = snapshot.get('site') or ''
    precio.cliente = snapshot.get('cliente') or ''
    precio.campania = snapshot.get('campania') or ''
    precio.year = int(snapshot.get('year') or str(snapshot.get('mes', '0'))[:4] or 0)
    precio.mes = snapshot.get('mes') or ''
    precio.precio_base = redondear_moneda(snapshot.get('precio_base') or 0)
    precio.alcance_porcentaje = snapshot.get('alcance_porcentaje') or 0
    precio.importe_fijo_mensual = redondear_moneda(snapshot.get('importe_fijo_mensual') or 0)
    precio.recalcular()


def buscar_variable_snapshot(snapshot):
    if not snapshot:
        return None
    variable_id = snapshot.get('id')
    if variable_id:
        encontrada = VariableCampania.query.get(variable_id)
        if encontrada:
            return encontrada
    return VariableCampania.query.filter_by(
        cliente=snapshot.get('cliente'),
        campania=snapshot.get('campania'),
        mes=snapshot.get('mes'),
    ).first()


def restaurar_variable_snapshot(variable, snapshot):
    variable.site = snapshot.get('site') or ''
    variable.cliente = snapshot.get('cliente') or ''
    variable.campania = snapshot.get('campania') or ''
    variable.year = int(snapshot.get('year') or str(snapshot.get('mes', '0'))[:4] or 0)
    variable.mes = snapshot.get('mes') or ''
    variable.porcentaje = snapshot.get('porcentaje') or 0


def buscar_tarifacion_snapshot(snapshot):
    if not snapshot:
        return None
    if snapshot.get('id'):
        encontrada = db.session.get(TarifacionCampania, snapshot['id'])
        if encontrada:
            return encontrada
    return TarifacionCampania.query.filter_by(
        cliente=snapshot.get('cliente'), campania=snapshot.get('campania'),
        concepto=snapshot.get('concepto'), mes=snapshot.get('mes'),
    ).first()


def restaurar_tarifacion_snapshot(registro, snapshot):
    registro.site = snapshot.get('site') or ''
    registro.cliente = snapshot.get('cliente') or ''
    registro.campania = snapshot.get('campania') or ''
    registro.concepto = snapshot.get('concepto') or 'Tarifación'
    registro.year = int(snapshot.get('year') or str(snapshot.get('mes', '0'))[:4] or 0)
    registro.mes = snapshot.get('mes') or ''
    registro.monto = snapshot.get('monto') or 0


def buscar_next_gen_snapshot(snapshot):
    if not snapshot:
        return None
    modelo = NextGenDolar if snapshot.get('tipo_registro') == 'dolar' else NextGenProducto
    if snapshot.get('id'):
        encontrado = db.session.get(modelo, snapshot['id'])
        if encontrado:
            return encontrado
    if modelo is NextGenDolar:
        return NextGenDolar.query.filter_by(mes=snapshot.get('mes')).first()
    return NextGenProducto.query.filter_by(
        cliente=snapshot.get('cliente'), campania=snapshot.get('campania'),
        producto=snapshot.get('producto'), mes=snapshot.get('mes'),
    ).first()


def restaurar_next_gen_snapshot(registro, snapshot):
    registro.year = int(snapshot.get('year') or str(snapshot.get('mes', '0'))[:4] or 0)
    registro.mes = snapshot.get('mes') or ''
    if isinstance(registro, NextGenDolar):
        registro.valor = snapshot.get('valor') or 0
    else:
        registro.site = snapshot.get('site') or ''
        registro.cliente = snapshot.get('cliente') or ''
        registro.campania = snapshot.get('campania') or ''
        registro.producto = snapshot.get('producto') or ''
        registro.cantidad_usd = snapshot.get('cantidad_usd') or 0


def buscar_site_proyeccion_snapshot(snapshot):
    if not snapshot:
        return None
    if snapshot.get('id'):
        encontrado = db.session.get(SiteProyeccion, snapshot['id'])
        if encontrado:
            return encontrado
    return SiteProyeccion.query.filter_by(cliente=snapshot.get('cliente'), campania=snapshot.get('campania')).first()


def restaurar_site_proyeccion_snapshot(registro, snapshot):
    registro.cliente = snapshot.get('cliente') or ''
    registro.campania = snapshot.get('campania') or ''
    registro.site = snapshot.get('site') or ''
    registro.cliente_destino = snapshot.get('cliente_destino') or None
    registro.campania_destino = snapshot.get('campania_destino') or None


def buscar_proforma_personal_snapshot(snapshot):
    if not snapshot:
        return None
    if snapshot.get('id'):
        encontrada = db.session.get(ProformaPersonal, snapshot['id'])
        if encontrada:
            return encontrada
    return ProformaPersonal.query.filter_by(
        tipo_proforma=snapshot.get('tipo_proforma') or 'Masivo',
        fdv=snapshot.get('fdv'), periodo=snapshot.get('periodo'),
        negocio=snapshot.get('negocio'), sitio_proveedor=snapshot.get('sitio_proveedor'),
        segmento=snapshot.get('segmento'), subsitio=snapshot.get('subsitio') or None,
        tipo_hora=snapshot.get('tipo_hora'),
    ).first()


def restaurar_proforma_personal_snapshot(registro, snapshot):
    campos = (
        'tipo_proforma', 'estado_proforma', 'fdv', 'periodo', 'negocio', 'sitio_proveedor', 'segmento', 'subsitio', 'tipo_hora',
        'total_horas', 'precio', 'monto_fijo', 'porcentaje_bono_kpi_vs',
        'monto_variable_kpi_vs', 'porcentaje_bono_ac', 'monto_variable_ac',
        'monto_variable', 'total_proyeccion', 'bono_porcentaje_total', 'archivo_origen',
    )
    for campo in campos:
        valor = snapshot.get(campo) or (
            'Masivo' if campo == 'tipo_proforma' else 'Proyectada' if campo == 'estado_proforma' else None
        )
        setattr(registro, campo, (valor or None) if campo == 'subsitio' else valor)


def limpiar_seguimiento_al_deshacer_proforma(snapshots):
    """Elimina datos auxiliares que ya no tienen una Proforma activa."""
    snapshots = [snapshot for snapshot in snapshots if snapshot and snapshot.get('periodo')]
    if not snapshots:
        return
    proformas_activas = ProformaPersonal.query.all()
    claves_activas = {
        clave_horas_auxiliar_personal(
            item.periodo, item.negocio, item.segmento, tipo_hora_seguimiento(item.tipo_hora),
        )
        for item in proformas_activas
    }
    campanias_activas = {normalizar_header(item.segmento) for item in proformas_activas}
    claves_proyectadas = {
        clave_horas_auxiliar_personal(
            item.periodo, item.negocio, item.segmento, tipo_hora_seguimiento(item.tipo_hora),
        )
        for item in proformas_activas
        if (item.estado_proforma or 'Proyectada') != 'Definitiva'
    }
    alcances_activos = {
        (item.periodo, item.tipo_proforma or 'Masivo') for item in proformas_activas
        if (item.estado_proforma or 'Proyectada') == 'Definitiva'
    }
    claves_afectadas = {
        clave_horas_auxiliar_personal(
            snapshot.get('periodo'), snapshot.get('negocio'), snapshot.get('segmento'),
            tipo_hora_seguimiento(snapshot.get('tipo_hora')),
        )
        for snapshot in snapshots
    }
    campanias_afectadas = {
        normalizar_header(snapshot.get('segmento')) for snapshot in snapshots if snapshot.get('segmento')
    }
    periodos_afectados = {snapshot.get('periodo') for snapshot in snapshots}
    for importacion in SeguimientoPersonalImportacion.query.all():
        contenido = contenido_seguimiento_personal(importacion)
        ajustes = contenido.get('ajustes_auxiliar_horas') or {}
        contenido['ajustes_auxiliar_horas'] = {
            clave: valor for clave, valor in ajustes.items()
            if clave not in claves_afectadas or clave in claves_activas
        }
        for clave in claves_afectadas & claves_proyectadas & set(contenido['ajustes_auxiliar_horas']):
            contenido['ajustes_auxiliar_horas'][clave].update({
                'definitiva': None, 'brutas': None, 'adh': None,
            })
        normalizaciones = contenido.get('ajustes_aux_normalizacion') or {}
        contenido['ajustes_aux_normalizacion'] = {
            clave: valor for clave, valor in normalizaciones.items()
            if clave not in campanias_afectadas or clave in campanias_activas
        }
        cierres = contenido.get('cierres_trafico_importados') or []
        for cierre in cierres:
            alcance = (str(cierre.get('periodo') or ''), cierre.get('tipo_proforma') or 'Masivo')
            if str(cierre.get('periodo') or '') in periodos_afectados and alcance not in alcances_activos:
                cierre['estado'] = 'Pendiente de Proforma definitiva'
        contenido['cierres_trafico_importados'] = cierres
        contenido.pop('periodos_definitivos_auxiliar', None)
        contenido.pop('cierres_auxiliar', None)
        importacion.contenido_hojas = zlib.compress(
            json.dumps(contenido, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 9,
        )


def lista_snapshots_historial(value):
    if not value:
        return []
    if isinstance(value, dict) and isinstance(value.get('proyecciones'), list):
        return value['proyecciones']
    if isinstance(value, dict) and isinstance(value.get('precios'), list):
        return value['precios']
    if isinstance(value, dict) and isinstance(value.get('variables'), list):
        return value['variables']
    if isinstance(value, dict) and isinstance(value.get('tarifaciones'), list):
        return value['tarifaciones']
    if isinstance(value, dict) and isinstance(value.get('next_gen'), list):
        return value['next_gen']
    if isinstance(value, dict) and isinstance(value.get('sites_proyeccion'), list):
        return value['sites_proyeccion']
    if isinstance(value, dict) and isinstance(value.get('proformas'), list):
        return value['proformas']
    if isinstance(value, dict) and isinstance(value.get('filas'), list):
        return value['filas']
    if isinstance(value, dict) and value.get('tipo_registro') in ('dolar', 'producto'):
        return [value]
    if isinstance(value, dict) and {'cliente', 'campania', 'site'}.issubset(value.keys()) and 'mes' not in value:
        return [value]
    if isinstance(value, dict) and {'cliente', 'campania', 'mes'}.issubset(value.keys()):
        return [value]
    if isinstance(value, dict) and {'fecha', 'requerido', 'staff'}.issubset(value.keys()):
        return [value]
    if isinstance(value, dict) and {'fecha', 'operaciones', 'staff'}.issubset(value.keys()):
        return [value]
    if isinstance(value, list):
        return value
    return []


def historial_movimiento_deshace(historial_id):
    patron = f'Deshacer movimiento #{historial_id}:%'
    return HistorialCambio.query.filter(
        HistorialCambio.accion == 'deshacer',
        HistorialCambio.resumen.like(patron),
    ).first() is not None


def existe_proyeccion_snapshot(snapshot):
    if not snapshot:
        return False
    query = ProyeccionMatriz.query
    proyeccion_id = snapshot.get('id')
    if proyeccion_id and query.filter_by(id=proyeccion_id).first():
        return True
    return query.filter_by(
        cliente=snapshot.get('cliente'),
        campania=snapshot.get('campania'),
        mes=snapshot.get('mes'),
    ).first() is not None


def existe_precio_snapshot(snapshot):
    if not snapshot:
        return False
    query = ProyeccionPrecio.query
    precio_id = snapshot.get('id')
    if precio_id and query.filter_by(id=precio_id).first():
        return True
    return query.filter_by(
        cliente=snapshot.get('cliente'),
        campania=snapshot.get('campania'),
        mes=snapshot.get('mes'),
    ).first() is not None


def existe_variable_snapshot(snapshot):
    if not snapshot:
        return False
    query = VariableCampania.query
    variable_id = snapshot.get('id')
    if variable_id and query.filter_by(id=variable_id).first():
        return True
    return query.filter_by(
        cliente=snapshot.get('cliente'),
        campania=snapshot.get('campania'),
        mes=snapshot.get('mes'),
    ).first() is not None


def existe_tarifacion_snapshot(snapshot):
    return buscar_tarifacion_snapshot(snapshot) is not None if snapshot else False


def existe_next_gen_snapshot(snapshot):
    return buscar_next_gen_snapshot(snapshot) is not None if snapshot else False


def existe_site_proyeccion_snapshot(snapshot):
    return buscar_site_proyeccion_snapshot(snapshot) is not None if snapshot else False


def metricas_matriz(registros):
    registros_totales = list(registros)
    registros = [r for r in registros_totales if not r.es_next_gen]
    resumen = resumen_registros(registros)
    facturado_horas = sum(r.facturado_horas for r in registros)
    variable_real = sum(r.variable_productivo_calculo for r in registros)
    facturado_bono = sum(r.facturado_bono for r in registros)
    penalizaciones = sum(r.penalizaciones_incumplimientos for r in registros)
    tarifacion = sum(r.tarifacion or 0 for r in registros_totales)
    netx_gen = sum(r.netx_gen or 0 for r in registros_totales)
    otros = sum(r.otros or 0 for r in registros_totales)
    objetivo_horas = sum(r.objetivo_facturacion_horas for r in registros)
    objetivo_bono = sum(r.objetivo_facturacion_bono for r in registros)
    horas_netas_facturadas = max(resumen['horas_facturadas'] - resumen['horas_penalizadas'], 0)
    valor_hora_objetivo, valor_hora_realizado, porcentaje_valor_hora = metricas_valor_hora(registros)
    horas_con_penalidad_adh = horas_netas_facturadas
    desvio_horas = horas_netas_facturadas - resumen['horas_objetivo']
    desvio_horas_monto = facturado_horas - objetivo_horas
    desvio_variable = variable_real - objetivo_bono
    neto_penalizaciones_bonos = facturado_bono + penalizaciones
    neto_otros_ajustes = 0
    total_objetivo = resumen['total_teorico']
    total_real = facturado_horas + variable_real + neto_penalizaciones_bonos + neto_otros_ajustes
    return {
        **resumen,
        'horas_netas_facturadas': round(horas_netas_facturadas, 2),
        'total_real': round(total_real, 2),
        'total_facturado': round(sum(r.total_dashboard for r in registros_totales), 2),
        'desvio': round(total_real - total_objetivo, 2),
        'porcentaje_cumplimiento': round(
            (total_real / total_objetivo * 100)
            if total_objetivo > 0 else 0,
            2
        ),
        'valor_hora_objetivo': valor_hora_objetivo,
        'valor_hora_realizado': valor_hora_realizado,
        'porcentaje_cumplimiento_horas': round(
            (resumen['horas_facturadas'] / resumen['horas_objetivo'] * 100)
            if resumen['horas_objetivo'] > 0 else 0,
            2
        ),
        'porcentaje_cumplimiento_logueo': round(
            (resumen['horas_facturadas'] / resumen['horas_objetivo'] * 100)
            if resumen['horas_objetivo'] > 0 else 0,
            2
        ),
        'porcentaje_cumplimiento_horas_adh': round(
            (horas_con_penalidad_adh / resumen['horas_objetivo'] * 100)
            if resumen['horas_objetivo'] > 0 else 0,
            2
        ),
        'porcentaje_valor_hora': porcentaje_valor_hora,
        'porcentaje_bono': round(
            (facturado_bono / objetivo_bono * 100)
            if objetivo_bono > 0 else 0,
            2
        ),
        'desvio_horas': round(desvio_horas, 2),
        'desvio_horas_monto': round(desvio_horas_monto, 2),
        'horas_obj': round(objetivo_horas, 2),
        'variable_obj': round(objetivo_bono, 2),
        'total_obj': round(total_objetivo, 2),
        'horas_real': round(facturado_horas, 2),
        'variable_real': round(variable_real, 2),
        'bonos_real': round(facturado_bono, 2),
        'penalizaciones_real': round(penalizaciones, 2),
        'tarifacion_real': round(tarifacion, 2),
        'netx_gen_real': round(netx_gen, 2),
        'otros_real': round(otros, 2),
        'penalizaciones_bonos': round(neto_penalizaciones_bonos, 2),
        'otros_ajustes': round(neto_otros_ajustes, 2),
        'desvio_variable': round(desvio_variable, 2),
        'desvio_penalizaciones_bonos': round(neto_penalizaciones_bonos, 2),
        'desvio_otros_ajustes': round(neto_otros_ajustes, 2),
    }


def matriz_grupos(registros, campo, meses):
    grupos = {}
    for registro in registros:
        nombre = (campo(registro) if callable(campo) else getattr(registro, campo)) or 'Sin asignar'
        grupos.setdefault(nombre, []).append(registro)

    salida = []
    for nombre, registros_grupo in grupos.items():
        por_mes = {}
        for mes in meses:
            registros_mes = [r for r in registros_grupo if r.mes == mes]
            por_mes[mes] = metricas_matriz(registros_mes) if registros_mes else None
        salida.append({
            'nombre': nombre,
            'total': metricas_matriz(registros_grupo),
            'meses': por_mes,
        })
    salida.sort(key=lambda item: item['nombre'])
    return salida


def matriz_servicios_por_jefatura(registros, meses):
    """Devuelve las campanas ordenadas dentro de cada jefatura."""
    por_jefatura = defaultdict(list)
    for registro in registros:
        por_jefatura[registro.jefe_site or 'Sin asignar'].append(registro)

    salida = []
    for jefatura in sorted(por_jefatura):
        servicios = matriz_grupos(por_jefatura[jefatura], 'campania', meses)
        for servicio in servicios:
            servicio['jefatura'] = jefatura
            salida.append(servicio)
    return salida


def validar_payload_facturacion(data, exigir_configuracion_valor_hora=True, preservar_valores_importados=False):
    errores = []
    es_next_gen = bool(data.get('es_next_gen'))
    es_personal_directo = bool(data.get('_importacion_directa_personal'))
    try:
        aplicar_excepcion_calculo(
            data,
            exigir_configuracion=exigir_configuracion_valor_hora,
            preservar_facturado_manual=preservar_valores_importados,
        )
    except ValueError as error:
        errores.append(str(error))
    tipo_jornada = normalizar_tipo_vh(data.get('tipo_jornada'))
    sin_restriccion_horas = tipo_jornada == TIPO_VH_PERSONAL_COBRANZAS
    for campo, mensaje in [
        ('fecha', 'La fecha es obligatoria'),
        ('mes', 'El mes de facturacion es obligatorio'),
        ('cliente', 'El cliente es obligatorio'),
        ('gerente', 'El gerente es obligatorio'),
        ('jefe_site', 'El jefe de site es obligatorio'),
        ('campania', 'La campaña es obligatoria'),
        ('subcampania', 'La sub campaña es obligatoria'),
        ('tipo_jornada', 'El tipo de VH es obligatorio'),
    ]:
        if es_next_gen and campo not in ('fecha', 'mes', 'cliente'):
            continue
        if not str(data.get(campo, '')).strip():
            errores.append(mensaje)

    try:
        horas_objetivo = parse_numero(data.get('horas_objetivo'))
        horas_facturadas = parse_numero(data.get('horas_facturadas'))
        horas_penalizadas = parse_numero(data.get('horas_penalizadas'))
        valor_hora = parse_numero(data.get('valor_hora'))
        valor_hora_objetivo = parse_numero(data.get('valor_hora_objetivo', valor_hora))
        importe_fijo = parse_numero(data.get('importe_fijo')) if data.get('importe_fijo') not in (None, '') else None
        variable_objetivo = parse_numero(data.get('variable_objetivo'))
        variable_productivo = parse_numero(data.get('variable_productivo'))
    except ValueError:
        errores.append('Hay valores numéricos con formato inválido')
        horas_objetivo = horas_facturadas = horas_penalizadas = valor_hora = valor_hora_objetivo = 0
        importe_fijo = None
        variable_objetivo = 0
        variable_productivo = 0
    if horas_objetivo < 0 and not es_personal_directo:
        errores.append('Las horas objetivo no pueden ser negativas')
    if horas_facturadas < 0 and not es_personal_directo:
        errores.append('Las horas facturadas no pueden ser negativas')
    if horas_penalizadas < 0 and not es_personal_directo:
        errores.append('Las horas penalizadas no pueden ser negativas')
    if not es_next_gen and not es_personal_directo and not sin_restriccion_horas and horas_penalizadas > horas_facturadas:
        errores.append('Las horas penalizadas no pueden superar las horas facturadas')
    if not es_next_gen and not es_personal_directo and not sin_restriccion_horas and valor_hora <= 0:
        errores.append('El valor hora debe ser mayor a 0')
    if not es_next_gen and not es_personal_directo and not sin_restriccion_horas and valor_hora_objetivo <= 0:
        errores.append('El valor hora objetivo debe ser mayor a 0')
    if importe_fijo is not None and importe_fijo < 0:
        errores.append('El importe fijo facturado no puede ser negativo')
    # El archivo operativo de Personal puede traer objetivo de bono negativo
    # para campañas con ajuste objetivo. Se conserva el valor fuente durante
    # la importación mensual, igual que ocurre con las horas negativas válidas.
    if variable_objetivo < 0 and not es_personal_directo:
        errores.append('Variable Objetivo no puede ser negativo')
    if tipo_jornada and tipo_jornada not in TIPOS_VH and not es_next_gen and not es_personal_directo:
        errores.append(f'El tipo de VH "{data.get("tipo_jornada", "")}" no es válido')
    if data.get('mes') and not mes_valido(data.get('mes')):
        errores.append('El mes de facturacion no es valido')
    return errores


def asegurar_asignacion_desde_registro(registro):
    campos = {
        'cliente': registro.cliente,
        'gerente': registro.gerente,
        'jefe_site': registro.jefe_site,
        'campania': registro.campania,
        'subcampania': registro.subcampania,
        'tipo_negocio': registro.tipo_negocio,
        'es_next_gen': bool(registro.es_next_gen),
    }
    if not all(valor for campo, valor in campos.items() if campo != 'tipo_negocio'):
        return None
    existente = AsignacionComercial.query.filter_by(**campos).first()
    if existente:
        existente.activa = True
        if not existente.segmento:
            existente.segmento = segmento_inferido_asignacion(
                existente.cliente, existente.campania, existente.subcampania, existente.tipo_negocio,
            )
        if not existente.grupo_facturacion:
            existente.grupo_facturacion = inferir_grupo_facturacion(existente.cliente, existente.campania)
        if not existente.campania_id:
            existente.campania_catalogo = obtener_o_crear_campania(registro.cliente, registro.campania)
        return existente
    campania = obtener_o_crear_campania(registro.cliente, registro.campania)
    asignacion = AsignacionComercial(
        **campos,
        campania_catalogo=campania,
        segmento=segmento_inferido_asignacion(
            campos.get('cliente'), campos.get('campania'), campos.get('subcampania'), campos.get('tipo_negocio'),
        ),
        grupo_facturacion=inferir_grupo_facturacion(campos.get('cliente'), campos.get('campania')),
    )
    db.session.add(asignacion)
    return asignacion


@main_bp.route('/')
@login_requerido
def index():
    """Dashboard principal"""
    return render_template('index.html')


@main_bp.route('/favicon.ico')
def favicon():
    return Response(status=204)


@main_bp.route('/cargar')
@carga_requerida
def cargar():
    """Vista de carga de datos"""
    return render_template('cargar.html')


@main_bp.route('/carga-datos-personal')
@carga_requerida
def carga_datos_personal():
    """Carga mensual focalizada de horas proyectadas de Personal."""
    year_actual = anio_operativo()
    years = {year_actual}
    for (mes,) in db.session.query(ProyeccionMatriz.mes).filter(
        ProyeccionMatriz.tipo_plp.isnot(None),
        ProyeccionMatriz.tipo_plp != '',
    ).distinct().all():
        if mes and re.fullmatch(r'\d{4}-\d{2}', mes):
            years.add(int(mes[:4]))
    return render_template(
        'carga_datos_personal.html',
        anio_actual=year_actual,
        anios_disponibles=sorted(years, reverse=True),
    )


@main_bp.route('/control')
@login_requerido
def control():
    """Vista de control de datos"""
    return render_template('control.html')


@main_bp.route('/resumen-horas')
@login_requerido
def resumen_horas():
    """Control mensual de dotación requerida y horas reales, como el cuadro Excel."""
    return render_template('resumen_horas.html')


@main_bp.route('/justificaciones')
@login_requerido
def justificaciones():
    """Vista de control de justificaciones de ajustes."""
    return render_template('justificaciones.html')


@main_bp.route('/comparativo')
@login_requerido
def comparativo():
    """Vista comparativa de horas objetivo contra horas facturadas"""
    return render_template('comparativo.html')


@main_bp.route('/matriz')
@login_requerido
def matriz():
    """Vista matricial mensual por gerencia y jefe de site."""
    return render_template('matriz.html')


@main_bp.route('/matriz-proyecciones')
@login_requerido
def matriz_proyecciones():
    """Vista de planificación mensual de dotación y horas proyectadas."""
    return render_template('matriz_proyecciones.html')


@main_bp.route('/matriz-precios')
@login_requerido
def matriz_precios():
    """Vista de planificación mensual de precios por campaña."""
    return render_template('matriz_precios.html')


@main_bp.route('/suma-fija')
@login_requerido
def suma_fija():
    """Importes mensuales por dotación que integran Facturación horas."""
    return render_template('suma_fija.html')


@main_bp.route('/resumen')
@login_requerido
def resumen():
    """Resumen anual de horas proyectadas por precio mensual."""
    return render_template('resumen.html')


@main_bp.route('/unificado')
@login_requerido
def unificado():
    return render_template('unificado.html')


@main_bp.route('/variable')
@login_requerido
def variable():
    """Vista de variables por campaña sobre facturación horas."""
    return render_template('variable.html')


@main_bp.route('/control-proyecciones')
@login_requerido
def control_proyecciones():
    """Vista de control mensual de horas y dotaciones proyectadas."""
    return render_template('control_proyecciones.html')


@main_bp.route('/notificaciones-proyecciones')
@login_requerido
def notificaciones_proyecciones():
    """Variaciones mensuales explicadas por campaña."""
    return render_template('notificaciones_proyecciones.html')


@main_bp.route('/indicadores')
@login_requerido
def indicadores():
    return render_template('indicadores.html')


@main_bp.route('/reloj')
@login_requerido
def reloj():
    """Reloj de cumplimiento de horas."""
    return render_template('reloj.html')


def construir_proyectado_vs_facturado_data(year):
    """Compara las fuentes por cliente y mes, conservando todos los importes."""
    proyeccion = consolidar_resumen_proyeccion(construir_resumen_proyeccion_data(year))
    detalles = [fila for fila in proyeccion['filas'] if fila.get('tipo') == 'detalle']
    registros = facturacion_por_anio(Facturacion2026.query, year).all()
    clientes_facturacion = {}
    for registro in registros:
        cliente = str(registro.cliente or 'Sin cliente').strip()
        clientes_facturacion.setdefault(normalizar_header(cliente), cliente)

    # Equivalencias entre el nombre de cuenta en el libro de Proyectados y el
    # cliente de Facturación. La identidad exacta tiene prioridad: si en otro
    # ejercicio ambos existen como clientes, permanecen independientes.
    equivalencias = {
        'banco bice': 'bice',
        'bsf': 'bsf carrefour',
        'banco credicoop': 'credicoop',
        'galicia seguros': 'galicia',
        'jonhson & jonhson': 'johnson & johnson',
        'bbva openpay': 'openpay',
        'apm - terminal 4': 'terminal 4',
        'santander getnet': 'santander',
        'personal cx': 'personal',
        'personal smb': 'personal',
        'personal soporte': 'personal',
    }
    nombres_equivalentes = {
        'bice': 'BICE', 'bsf carrefour': 'BSF Carrefour', 'credicoop': 'Credicoop',
        'galicia': 'Galicia', 'johnson & johnson': 'Johnson & Johnson',
        'openpay': 'Openpay', 'terminal 4': 'TERMINAL 4', 'santander': 'Santander',
        'personal': 'Personal',
    }

    def cliente_proyectado(nombre):
        nombre = str(nombre or 'Sin cliente').strip()
        clave = normalizar_header(nombre)
        destino = clave if clave in clientes_facturacion else equivalencias.get(clave, clave)
        return clientes_facturacion.get(destino, nombres_equivalentes.get(destino, nombre))

    filas = {}

    def acumular(mes, cliente, campo, importe):
        clave = (mes, normalizar_header(cliente))
        fila = filas.setdefault(clave, {
            'mes': mes, 'cliente': cliente, 'teorico': 0, 'proyectado': 0, 'facturado': 0,
        })
        fila[campo] += numero_seguro(importe)

    for detalle in detalles:
        cliente = cliente_proyectado(detalle['cliente'])
        for mes, importe in detalle.get('meses', {}).items():
            if importe:
                acumular(mes, cliente, 'proyectado', importe)

    for registro in registros:
        cliente = str(registro.cliente or 'Sin cliente').strip()
        acumular(registro.mes, cliente, 'teorico', registro.total_teorico)
        acumular(registro.mes, cliente, 'facturado', registro.total_dashboard)

    resultado = sorted(filas.values(), key=lambda fila: (fila['mes'], normalizar_header(fila['cliente'])))
    for fila in resultado:
        for campo in ('teorico', 'proyectado', 'facturado'):
            fila[campo] = round(fila[campo], 6)
    return {'success': True, 'year': year, 'filas': resultado,
            'meses': [f'{year}-{mes:02d}' for mes in range(1, 13)]}


@main_bp.route('/proyectado-vs-facturado')
@login_requerido
def proyectado_vs_facturado():
    if not usuario_actual().puede_ver_directorio:
        return respuesta_no_autorizado()
    years = anios_facturacion_disponibles()
    for model in (ProyeccionMatriz, ProyeccionPrecio, NextGenProducto):
        for (mes,) in db.session.query(model.mes).distinct().all():
            if mes and str(mes)[:4].isdigit():
                years.add(int(str(mes)[:4]))
    years.add(anio_operativo())
    return render_template('proyectado_vs_facturado.html', anios_disponibles=sorted(years, reverse=True),
                           anio_actual=anio_operativo())


@main_bp.route('/api/proyectado-vs-facturado', methods=['GET'])
@login_requerido
def api_proyectado_vs_facturado():
    if not usuario_actual().puede_ver_directorio:
        return respuesta_no_autorizado()
    try:
        year = int(request.args.get('year') or anio_operativo())
        if not 2020 <= year <= 2100:
            raise ValueError
    except ValueError:
        return jsonify({'success': False, 'errores': ['Año no válido']}), 400
    return jsonify(construir_proyectado_vs_facturado_data(year))


@main_bp.route('/api/catalogos/normalizaciones-proyectados', methods=['GET', 'POST'])
@edicion_requerida
def api_normalizaciones_proyectados():
    try:
        year = int(request.args.get('year') or anio_operativo())
        if not 2020 <= year <= 2100:
            raise ValueError
    except ValueError:
        return jsonify({'success': False, 'errores': ['Año no válido']}), 400

    resumen = consolidar_resumen_proyeccion(construir_resumen_proyeccion_data(year))
    fuentes = {}
    for fila in resumen['filas']:
        if fila.get('tipo') != 'detalle':
            continue
        clave = (normalizar_header(fila['cliente']), normalizar_nombre_variable(fila['campania']))
        fuente = fuentes.setdefault(clave, {
            'cliente': fila['cliente'], 'servicio': fila['campania'], 'proyectado': 0,
            'vigente': True, 'origenes': [],
        })
        fuente['proyectado'] += numero_seguro(fila.get('total'))
        for origen in fila.get('origenes', []):
            if origen not in fuente['origenes']:
                fuente['origenes'].append(origen)

    if request.method == 'POST':
        data = request.get_json(silent=True) or {}
        origen = (normalizar_header(data.get('cliente_proyectado')),
                  normalizar_nombre_variable(data.get('servicio_proyectado')))
        ids = data.get('campania_ids', [data.get('campania_id')])
        try:
            if not isinstance(ids, list) or not ids:
                raise ValueError
            if any(isinstance(item, bool) or not str(item).isdigit() for item in ids):
                raise ValueError
            ids = list(dict.fromkeys(int(item) for item in ids))
        except (TypeError, ValueError):
            return jsonify({'success': False, 'errores': ['Elegí una o más campañas de Facturación']}), 400
        if origen not in fuentes:
            return jsonify({'success': False, 'errores': ['El nombre proyectado no existe en el año seleccionado']}), 400
        campanias = Campania.query.filter(Campania.id.in_(ids)).all()
        if len(campanias) != len(ids):
            return jsonify({'success': False, 'errores': ['La campaña de Facturación no existe']}), 404
        existentes = {item.campania_id: item for item in
                      NormalizacionNombreProyectado.query.filter(
                          NormalizacionNombreProyectado.campania_id.in_(ids)).all()}
        guardadas = []
        for campania_id in ids:
            relacion = existentes.get(campania_id)
            antes = relacion.to_dict() if relacion else None
            if relacion is None:
                relacion = NormalizacionNombreProyectado(campania_id=campania_id)
                db.session.add(relacion)
            relacion.cliente_proyectado = fuentes[origen]['cliente']
            relacion.servicio_proyectado = fuentes[origen]['servicio']
            db.session.flush()
            despues = relacion.to_dict()
            if antes != despues:
                registrar_historial(
                    'edicion' if antes else 'creacion', 'normalizacion_proyectados', relacion.id,
                    f"Vinculación: {despues['cliente_facturacion']} / {despues['servicio_facturacion']}",
                    antes=antes, despues=despues)
            guardadas.append(relacion)
        db.session.commit()
        return jsonify({'success': True,
                        'mensaje': f'{len(guardadas)} correspondencias guardadas como referencia.',
                        'normalizaciones': [item.to_dict() for item in guardadas],
                        'normalizacion': guardadas[0].to_dict()})

    relaciones = NormalizacionNombreProyectado.query.order_by(NormalizacionNombreProyectado.id).all()
    for relacion in relaciones:
        clave = (normalizar_header(relacion.cliente_proyectado),
                 normalizar_nombre_variable(relacion.servicio_proyectado))
        fuentes.setdefault(clave, {'cliente': relacion.cliente_proyectado,
                                   'servicio': relacion.servicio_proyectado,
                                   'proyectado': 0, 'vigente': False, 'origenes': []})
    usos = defaultdict(int)
    for registro in facturacion_por_anio(Facturacion2026.query, year).all():
        cliente = normalizar_header(registro.cliente)
        campania = normalizar_nombre_variable(registro.campania)
        subcampania = normalizar_nombre_variable(registro.subcampania)
        usos[(cliente, campania)] += 1
        if subcampania != campania:
            usos[(cliente, subcampania)] += 1
    campanias = Campania.query.order_by(Campania.cliente, Campania.nombre).all()
    return jsonify({
        'success': True, 'year': year,
        'proyectados': sorted(fuentes.values(), key=lambda item: (
            not item['vigente'], -abs(item['proyectado']),
            normalizar_header(item['cliente']), normalizar_nombre_variable(item['servicio']))),
        'facturacion': [{'id': item.id, 'cliente': item.cliente, 'servicio': item.nombre,
                         'activa': bool(item.activa),
                         'registros': usos[(normalizar_header(item.cliente),
                                            normalizar_nombre_variable(item.nombre))]}
                        for item in campanias],
        'normalizaciones': [relacion.to_dict() for relacion in relaciones],
    })


@main_bp.route('/api/catalogos/normalizaciones-proyectados/<int:normalizacion_id>', methods=['DELETE'])
@edicion_requerida
def api_eliminar_normalizacion_proyectados(normalizacion_id):
    relacion = db.session.get(NormalizacionNombreProyectado, normalizacion_id)
    if not relacion:
        return jsonify({'success': False, 'errores': ['La correspondencia no existe']}), 404
    registrar_historial('eliminacion', 'normalizacion_proyectados', relacion.id,
                        'Vinculación quitada', antes=relacion.to_dict())
    db.session.delete(relacion)
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Correspondencia quitada'})


@main_bp.route('/api/catalogos/normalizaciones-proyectados/historial', methods=['GET'])
@edicion_requerida
def api_historial_normalizaciones_proyectados():
    items = HistorialCambio.query.filter_by(entidad='normalizacion_proyectados').order_by(
        HistorialCambio.creado_en.desc(), HistorialCambio.id.desc()).limit(100).all()
    return jsonify({'success': True, 'historial': [item.to_dict() for item in items]})


@main_bp.route('/proyectados/exportar.xlsx')
@login_requerido
def exportar_proyectados():
    from app.proyecciones_export import crear_exportacion_proyectados
    if not usuario_actual().puede_ver_proyecciones:
        return respuesta_no_autorizado()
    try:
        year = int(request.args.get('year') or anio_operativo())
        if not 2020 <= year <= 2100:
            raise ValueError
    except ValueError:
        return jsonify({'success': False, 'errores': ['Año no válido']}), 400
    return send_file(crear_exportacion_proyectados(year), as_attachment=True,
                     download_name=f'Proyectados_{year}.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@main_bp.route('/directorio/exportar.xlsx')
@login_requerido
def exportar_directorio():
    """Exporta datos y resúmenes legibles de todas las pantallas de Directorio."""
    from inspect import unwrap
    from app.directorio_export import (
        comparativo_clientes_desde_fuentes, crear_libro_directorio,
        indicadores_desde_historico,
    )

    if not usuario_actual().puede_ver_directorio:
        return respuesta_no_autorizado()
    try:
        year = int(request.args.get('year') or anio_operativo())
        if not 2020 <= year <= 2100:
            raise ValueError
    except ValueError:
        return jsonify({'success': False, 'errores': ['Año no válido']}), 400

    app = current_app._get_current_object()
    cache = {}

    def datos(funcion, **params):
        key = (funcion.__name__, tuple(sorted(params.items())))
        if key not in cache:
            with app.test_request_context('/api/' + funcion.__name__, query_string=params):
                response = unwrap(funcion)()
                payload = response.get_json()
                if not isinstance(payload, dict) or payload.get('success') is False:
                    raise ValueError(f'No se pudieron obtener los datos de {funcion.__name__}')
                cache[key] = payload
        return cache[key]

    historico_actual = datos(api_historico_clientes, year=year)
    historico_anterior = datos(api_historico_clientes, year=year - 1)
    dotaciones_actual = datos(api_dotaciones_clientes, year=year)
    dotaciones_anterior = datos(api_dotaciones_clientes, year=year - 1)
    mes_base = dotaciones_actual.get('diciembre_base')
    dotaciones_actual['base_por_cliente'] = {
        item['cliente']: item.get('meses', {}).get(mes_base)
        for item in dotaciones_anterior.get('clientes', [])
    }
    indicador = datos(api_indicadores, year=year)
    screens = [
        ('Proyectado vs Facturado', construir_proyectado_vs_facturado_data(year)),
        ('Reloj', {'reloj': indicador['reloj']}),
        ('Indicadores', indicadores_desde_historico(historico_anterior, historico_actual, year)),
        ('Dotaciones', dotaciones_actual),
        ('Gráficos dotaciones', datos(api_graficos_dotaciones)),
        ('Evolutivo dotaciones', datos(api_graficos_evolutivo_dotaciones)),
        ('Variación interanual', datos(api_variacion_anual, year=year)),
        ('Variación horas clientes', datos(api_variacion_horas_clientes, year=year)),
        ('Dashboard operativo', datos(api_dashboard_operativo, year=year)),
        ('Histórico clientes', historico_actual),
        ('Cumplimiento horas', datos(api_cumplimiento_horas_clientes, year=year)),
        ('Cumplimiento facturación', datos(api_cumplimiento_facturacion_clientes, year=year)),
        ('Apertura desvíos clientes', construir_apertura_desvios_clientes(year)),
        ('Comparativo interanual', datos(api_comparativo_interanual, year=year)),
        ('Comparativo anual clientes', comparativo_clientes_desde_fuentes(
            historico_anterior, historico_actual, dotaciones_anterior, dotaciones_actual, year)),
        ('Ratio Staff Operaciones 1', datos(api_ratio_eli)),
        ('Ratio Staff Operaciones 2', datos(api_ratio_eli_ii)),
        ('Share', datos(api_share)),
    ]
    contenido = crear_libro_directorio(screens, year)
    return send_file(contenido, as_attachment=True,
                     download_name=f'Directorio_{year}.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@main_bp.route('/dotaciones')
@login_requerido
def dotaciones():
    """Evolución y carga mensual de dotaciones."""
    return render_template('dotaciones.html')


@main_bp.route('/graficos-dotaciones')
@login_requerido
def graficos_dotaciones():
    return render_template('graficos_dotaciones.html')


@main_bp.route('/graficos-evolutivo-dotaciones')
@login_requerido
def graficos_evolutivo_dotaciones():
    return render_template('graficos_evolutivo_dotaciones.html')


@main_bp.route('/comparativo-anual-clientes')
@login_requerido
def comparativo_anual_clientes():
    anios = {fila[0] for fila in db.session.query(HistoricoClienteMensual.year).distinct().all()}
    anios.update(anios_facturacion_disponibles())
    anios.update(fila[0].year for fila in db.session.query(DotacionClienteMensual.fecha).distinct().all() if fila[0])
    anios = sorted(anio for anio in anios if anio >= 2024)
    return render_template('comparativo_anual_clientes.html', anios_comparativo=anios,
                           anio_comparativo=anios[-1] if anios else anio_operativo())


@main_bp.route('/ratio-eli')
@login_requerido
def ratio_eli():
    return render_template('ratio_eli.html')


@main_bp.route('/api/ratio-eli', methods=['GET'])
@login_requerido
def api_ratio_eli():
    ruta = os.path.join(current_app.root_path, 'data', 'ratio_eli_historico.json')
    with open(ruta, encoding='utf-8') as archivo:
        base = json.load(archivo)
    for mes, requerido, staff in base:
        fecha = datetime.strptime(mes, '%Y-%m').date()
        if not RatioEliMensual.query.filter_by(fecha=fecha).first():
            db.session.add(RatioEliMensual(fecha=fecha, requerido=requerido, staff=staff))
    db.session.commit()
    registros = RatioEliMensual.query.filter(RatioEliMensual.fecha >= date(2023, 1, 1)).order_by(RatioEliMensual.fecha).all()
    return jsonify({'success': True, 'serie': [x.to_dict() for x in registros]})


@main_bp.route('/api/ratio-eli', methods=['POST'])
@edicion_requerida
def api_guardar_ratio_eli():
    data=request.get_json(silent=True) or {}
    try:
        fecha=datetime.strptime(str(data.get('mes') or ''),'%Y-%m').date(); requerido=parse_numero(data.get('requerido')); staff=parse_numero(data.get('staff'))
        if requerido<=0 or staff<0: raise ValueError
    except (TypeError,ValueError): return jsonify({'success':False,'errores':['Datos inválidos']}),400
    r=RatioEliMensual.query.filter_by(fecha=fecha).first(); antes=r.to_dict() if r else None
    if not r: r=RatioEliMensual(fecha=fecha,requerido=requerido,staff=staff);db.session.add(r)
    else: r.requerido,r.staff=requerido,staff
    db.session.flush(); registrar_historial('edicion' if antes else 'creacion','ratio_eli_mensual',fecha.isoformat(),f'Ratio Staff / Operaciones 1: {fecha:%m/%Y}',antes=antes,despues=r.to_dict());db.session.commit()
    return jsonify({'success':True,'mensaje':'Mes guardado'})


@main_bp.route('/ratio-eli-ii')
@login_requerido
def ratio_eli_ii():
    return render_template('ratio_eli_ii.html')


@main_bp.route('/api/ratio-eli-ii', methods=['GET'])
@login_requerido
def api_ratio_eli_ii():
    ruta = os.path.join(current_app.root_path, 'data', 'ratio_eli_ii_historico.json')
    with open(ruta, encoding='utf-8') as archivo:
        base = json.load(archivo)
    for mes, operaciones, staff, operaciones_importe, staff_importe in base:
        fecha = datetime.strptime(mes, '%Y-%m').date()
        registro = RatioEliIIMensual.query.filter_by(fecha=fecha).first()
        if not registro:
            db.session.add(RatioEliIIMensual(fecha=fecha, operaciones=operaciones, staff=staff,
                                             operaciones_importe=operaciones_importe, staff_importe=staff_importe))
        elif not registro.operaciones_importe and not registro.staff_importe:
            registro.operaciones_importe, registro.staff_importe = operaciones_importe, staff_importe
    db.session.commit()
    registros = RatioEliIIMensual.query.order_by(RatioEliIIMensual.fecha).all()
    return jsonify({'success': True, 'serie': [x.to_dict() for x in registros]})


@main_bp.route('/api/ratio-eli-ii', methods=['POST'])
@edicion_requerida
def api_guardar_ratio_eli_ii():
    data = request.get_json(silent=True) or {}
    try:
        fecha = datetime.strptime(str(data.get('mes') or ''), '%Y-%m').date()
        operaciones = parse_numero(data.get('operaciones'))
        staff = parse_numero(data.get('staff'))
        operaciones_importe = parse_numero(data.get('operaciones_importe'))
        staff_importe = parse_numero(data.get('staff_importe'))
        if operaciones <= 0 or staff < 0 or operaciones_importe <= 0 or staff_importe < 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['Datos invalidos']}), 400
    registro = RatioEliIIMensual.query.filter_by(fecha=fecha).first()
    antes = registro.to_dict() if registro else None
    if not registro:
        registro = RatioEliIIMensual(fecha=fecha, operaciones=operaciones, staff=staff,
                                     operaciones_importe=operaciones_importe, staff_importe=staff_importe)
        db.session.add(registro)
    else:
        registro.operaciones, registro.staff = operaciones, staff
        registro.operaciones_importe, registro.staff_importe = operaciones_importe, staff_importe
    db.session.flush()
    registrar_historial('edicion' if antes else 'creacion', 'ratio_eli_ii_mensual', fecha.isoformat(),
                        f'Ratio Staff / Operaciones 2: {fecha:%m/%Y}', antes=antes, despues=registro.to_dict())
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Mes guardado'})


@main_bp.route('/share')
@login_requerido
def share():
    return render_template('share.html')


@main_bp.route('/api/share', methods=['GET'])
@login_requerido
def api_share():
    ruta_usa = os.path.join(current_app.root_path, 'data', 'share_usa_historico.json')
    with open(ruta_usa, encoding='utf-8') as archivo:
        base_usa = json.load(archivo)
        usa_historico = {int(year): float(valor) for year, valor in base_usa['horas'].items()}
        usa_dotaciones = {int(year): float(valor) for year, valor in base_usa['dotaciones'].items()}
    anios_historico = {x[0] for x in db.session.query(HistoricoClienteMensual.year).distinct().all()}
    anios_dotacion = {x[0] for x in db.session.query(func.extract('year', DotacionClienteMensual.fecha)).distinct().all()}
    anios_facturacion = anios_facturacion_disponibles()
    anios = sorted({
        int(x) for x in anios_historico | anios_dotacion | anios_facturacion
        if x and int(x) >= 2020
    })
    horas_por_anio = {}
    dotaciones_por_anio = {}

    for year in anios:
        por_clave = {}
        for registro in HistoricoClienteMensual.query.filter_by(year=year).all():
            base = registro.base_dict()
            por_clave[(registro.mes, registro.cliente)] = {
                'real': float(base.get('horas_realizadas') or 0),
            }
        clientes = {}
        for (_, cliente), item in por_clave.items():
            clientes[cliente] = clientes.get(cliente, 0) + item['real']
        def suma_clientes(predicado):
            return sum(valor for nombre, valor in clientes.items() if predicado(normalizar_header(nombre.strip("'\""))))
        if year <= 2022:
            personal = suma_clientes(lambda nombre: nombre in ('cablevision', 'telecom'))
        else:
            personal = suma_clientes(lambda nombre: nombre in ('telecom', 'personal'))
        santander = suma_clientes(lambda nombre: nombre == 'santander')
        usa = usa_historico.get(year, suma_clientes(lambda nombre: nombre in ('abbey usa', 'usa')))
        total = sum(clientes.values())
        multicampania = total - personal - santander - usa
        horas_por_anio[year] = {'Personal': personal, 'Santander': santander,
                                'Multicampania': multicampania, 'USA': usa, 'Total': total}

        meses = {}
        for fila in DotacionClienteMensual.query.filter(func.extract('year', DotacionClienteMensual.fecha) == year).all():
            mes = fila.fecha.strftime('%Y-%m')
            item = meses.setdefault(mes, {'Personal': 0, 'Santander': 0, 'Multicampania': 0, 'USA': 0})
            nombre = normalizar_header(fila.cliente)
            if nombre in ('personal', 'telecom', 'cablevision'):
                grupo = 'Personal'
            elif nombre == 'santander':
                grupo = 'Santander'
            elif nombre in ('abbey usa', 'usa'):
                grupo = 'USA'
            else:
                grupo = 'Multicampania'
            item[grupo] += float(fila.dotacion or 0)
        cantidad_meses = len(meses)
        promedios = {grupo: (sum(m[grupo] for m in meses.values()) / cantidad_meses if cantidad_meses else 0)
                     for grupo in ('Personal', 'Santander', 'Multicampania', 'USA')}
        promedios['Total'] = sum(promedios.values())
        if year in usa_dotaciones:
            promedios['USA'] = usa_dotaciones[year]
            promedios['Multicampania'] = promedios['Total'] - promedios['Personal'] - promedios['Santander'] - promedios['USA']
        dotaciones_por_anio[year] = promedios

    def con_share(base):
        salida = []
        for year in anios:
            valores = base.get(year, {})
            total = float(valores.get('Total') or 0)
            fila = {'year': year, **valores}
            fila['shares'] = {grupo: (float(valores.get(grupo) or 0) / total if total else 0)
                              for grupo in ('Personal', 'Santander', 'Multicampania', 'USA')}
            fila['personal_santander'] = float(valores.get('Personal') or 0) + float(valores.get('Santander') or 0)
            fila['share_personal_santander'] = fila['personal_santander'] / total if total else 0
            salida.append(fila)
        return salida

    return jsonify({'success': True, 'anios': anios, 'horas': con_share(horas_por_anio),
                    'dotaciones': con_share(dotaciones_por_anio)})


@main_bp.route('/variacion-anual')
@login_requerido
def variacion_anual():
    return render_template('variacion_anual.html')


@main_bp.route('/variacion-horas-clientes')
@login_requerido
def variacion_horas_clientes():
    return render_template('variacion_horas_clientes.html')


@main_bp.route('/dashboard-operativo')
@login_requerido
def dashboard_operativo():
    return render_template('dashboard_operativo.html')


@main_bp.route('/historico-clientes')
@login_requerido
def historico_clientes():
    return render_template('historico_clientes.html')


@main_bp.route('/cumplimiento-horas-clientes')
@login_requerido
def cumplimiento_horas_clientes():
    return render_template('cumplimiento_horas_clientes.html')


@main_bp.route('/cumplimiento-facturacion-clientes')
@login_requerido
def cumplimiento_facturacion_clientes():
    return render_template('cumplimiento_facturacion_clientes.html')


@main_bp.route('/apertura-desvios-clientes')
@login_requerido
def apertura_desvios_clientes():
    return render_template('apertura_desvios_clientes.html')


@main_bp.route('/comparativo-interanual')
@login_requerido
def comparativo_interanual():
    return render_template('comparativo_interanual.html')


@main_bp.route('/calendario-operativo')
@login_requerido
def calendario_operativo():
    """Configuración anual de feriados operativos."""
    return render_template('calendario_operativo.html')


@main_bp.route('/catalogos')
@edicion_requerida
def catalogos():
    """Vista de alta de datos maestros"""
    return render_template('catalogos.html')


@main_bp.route('/catalogos/crear', methods=['GET', 'POST'])
@edicion_requerida
def catalogos_crear():
    """Alta simple de datos maestros desde formulario HTML."""
    if request.method == 'GET':
        return redirect(url_for('main.catalogos'))
    respuesta = crear_asignacion_desde_request()
    status = respuesta[1] if isinstance(respuesta, tuple) and len(respuesta) > 1 else getattr(respuesta, 'status_code', 200)
    if status >= 400:
        return redirect(url_for('main.catalogos', estado='error'))
    return redirect(url_for('main.catalogos', estado='creado'))


@main_bp.route('/login')
def login():
    """Vista de acceso y primera configuracion."""
    asegurar_administrador_inicial()
    if requiere_login():
        if usuario_actual().debe_cambiar_password:
            return redirect(url_for('main.cambiar_password_obligatorio'))
        return redirect(url_for('main.index'))
    email_bloqueado = session.get('login_bloqueado_email', '')
    segundos = segundos_bloqueo_login(email_bloqueado) if email_bloqueado else 0
    return render_template('login.html', requiere_setup=requiere_configuracion_web(),
                           bloqueo_login={'email': email_bloqueado, 'retry_after': segundos})


@main_bp.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return redirect(url_for('main.login'))


@main_bp.route('/cambiar-contrasena')
def cambiar_password_obligatorio():
    usuario = usuario_actual()
    if not usuario or not usuario.activo:
        return redirect(url_for('main.login'))
    if not usuario.debe_cambiar_password:
        return redirect(url_for('main.index'))
    return render_template('cambiar_password.html')


@main_bp.route('/api/auth/cambiar-contrasena', methods=['POST'])
def api_cambiar_password_obligatorio():
    usuario = usuario_actual()
    if not usuario or not usuario.activo:
        return jsonify({'success': False, 'errores': ['No autorizado']}), 403
    data = request.get_json(silent=True) or {}
    actual = str(data.get('password_actual') or '')
    nueva = str(data.get('password_nueva') or '')
    confirmacion = str(data.get('password_confirmacion') or '')
    errores = []
    if not usuario.check_password(actual):
        errores.append('La contrasena temporal no es correcta')
    if len(nueva) < 8:
        errores.append('La nueva contrasena debe tener al menos 8 caracteres')
    elif nueva.lower() == nueva or nueva.upper() == nueva or not any(c.isdigit() for c in nueva):
        errores.append('La nueva contrasena debe combinar mayusculas, minusculas y numeros')
    if nueva != confirmacion:
        errores.append('La confirmacion no coincide')
    if nueva and usuario.check_password(nueva):
        errores.append('La nueva contrasena debe ser diferente de la temporal')
    if errores:
        return jsonify({'success': False, 'errores': errores}), 400
    usuario.set_password(nueva)
    usuario.debe_cambiar_password = False
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Contrasena actualizada correctamente'})


@main_bp.route('/usuarios')
@admin_requerido
def usuarios():
    """Vista de administracion de usuarios."""
    plantillas = {}
    for rol in ROLES_USUARIO:
        plantillas[rol] = {}
        for puesto in PUESTOS_POR_ROL.get(rol, ('',)):
            permisos = permisos_perfil(rol, puesto)
            plantillas[rol][puesto] = {**permisos, 'modulos': sorted(permisos['modulos'])}
    return render_template('usuarios.html', roles=ROLES_USUARIO, puestos_por_rol=PUESTOS_POR_ROL,
                           plantillas_permisos=plantillas)


@main_bp.route('/historial')
@eliminacion_requerida
def historial():
    """Vista de historial de modificaciones y eliminaciones."""
    return render_template('historial.html')


@main_bp.route('/guia-usuario')
@login_requerido
def guia_usuario():
    """Abre la guia funcional, independiente de la documentacion tecnica."""
    ruta = os.path.abspath(os.path.join(current_app.root_path, '..', 'docs', 'guia_usuario.html'))
    # Se devuelve como respuesta HTML normal para que after_request pueda
    # incorporar el nonce CSP al <style> y al <script> embebidos.
    contenido = Path(ruta).read_text(encoding='utf-8')
    return Response(contenido, content_type='text/html; charset=utf-8')


class _TextoDesdeHtml(HTMLParser):
    """Convierte la guia HTML en texto legible para su version PDF."""

    def __init__(self):
        super().__init__()
        self.partes = []
        self.omitir = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('style', 'script'):
            self.omitir += 1
        elif tag in ('h1', 'h2', 'h3', 'h4', 'p', 'li', 'tr', 'section'):
            self.partes.append('\n')

    def handle_endtag(self, tag):
        if tag in ('style', 'script') and self.omitir:
            self.omitir -= 1
        elif tag in ('h1', 'h2', 'h3', 'h4', 'p', 'li', 'tr'):
            self.partes.append('\n')

    def handle_data(self, data):
        if not self.omitir:
            self.partes.append(data)

    def texto(self):
        texto = ''.join(self.partes)
        texto = re.sub(r'[ \t]+', ' ', texto)
        texto = re.sub(r'\n\s*\n\s*\n+', '\n\n', texto)
        return texto.strip()


def _pdf_desde_texto(titulo, texto):
    """Genera un PDF simple y portable sin dependencias externas."""
    lineas = [titulo, '']
    for linea_original in texto.splitlines():
        linea = linea_original.strip()
        if not linea:
            lineas.append('')
            continue
        lineas.extend(textwrap.wrap(linea, width=92, break_long_words=False) or [''])

    lineas_por_pagina = 50
    paginas = [lineas[i:i + lineas_por_pagina] for i in range(0, len(lineas), lineas_por_pagina)]
    objetos = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'',  # Se completa cuando se conocen todas las paginas.
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
    ]
    referencias_paginas = []

    def escapar_pdf(linea):
        datos = linea.encode('cp1252', errors='replace')
        return datos.replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)')

    for pagina in paginas:
        comandos = [b'BT', b'/F1 10 Tf', b'48 800 Td', b'14 TL']
        for linea in pagina:
            comandos.append(b'(' + escapar_pdf(linea) + b') Tj')
            comandos.append(b'T*')
        comandos.append(b'ET')
        contenido = b'\n'.join(comandos)
        numero_pagina = len(objetos) + 1
        numero_contenido = numero_pagina + 1
        referencias_paginas.append(numero_pagina)
        objetos.append(
            f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] '
            f'/Resources << /Font << /F1 3 0 R >> >> /Contents {numero_contenido} 0 R >>'.encode()
        )
        objetos.append(
            f'<< /Length {len(contenido)} >>\nstream\n'.encode() + contenido + b'\nendstream'
        )

    hijos = ' '.join(f'{numero} 0 R' for numero in referencias_paginas)
    objetos[1] = f'<< /Type /Pages /Kids [{hijos}] /Count {len(referencias_paginas)} >>'.encode()

    salida = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = [0]
    for numero, objeto in enumerate(objetos, start=1):
        offsets.append(len(salida))
        salida.extend(f'{numero} 0 obj\n'.encode())
        salida.extend(objeto)
        salida.extend(b'\nendobj\n')
    inicio_xref = len(salida)
    salida.extend(f'xref\n0 {len(objetos) + 1}\n'.encode())
    salida.extend(b'0000000000 65535 f \n')
    for offset in offsets[1:]:
        salida.extend(f'{offset:010d} 00000 n \n'.encode())
    salida.extend(
        f'trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\n'
        f'startxref\n{inicio_xref}\n%%EOF\n'.encode()
    )
    return bytes(salida)


@main_bp.route('/guia-usuario/descargar')
@login_requerido
def descargar_guia_usuario():
    """Descarga la guia maquetada en PDF para cualquier usuario autenticado."""
    ruta = os.path.abspath(os.path.join(current_app.root_path, '..', 'docs', 'guia_usuario.pdf'))
    return send_file(
        ruta,
        mimetype='application/pdf',
        as_attachment=True,
        download_name='Guia_de_usuario_Dashboard_Facturacion.pdf',
    )


@main_bp.route('/documentacion-tecnica/descargar')
@documentacion_requerida
def descargar_documentacion_tecnica():
    """Descarga la documentación técnica maquetada; solo para administradores."""
    ruta = os.path.abspath(os.path.join(current_app.root_path, '..', 'docs', 'documentacion_tecnica.pdf'))
    return send_file(
        ruta,
        mimetype='application/pdf',
        as_attachment=True,
        download_name='Documentacion_tecnica_Dashboard_Facturacion.pdf',
    )


@main_bp.route('/documentacion-tecnica/esquema/<motor>')
@documentacion_requerida
def descargar_esquema_base_datos(motor):
    """Descarga el DDL completo entregable al responsable de la base."""
    if str(motor or '').lower() == 'pdf':
        ruta = os.path.abspath(os.path.join(current_app.root_path, '..', 'docs', 'esquema_base_datos.pdf'))
        return send_file(
            ruta,
            mimetype='application/pdf',
            as_attachment=True,
            download_name='Esquema_Base_Datos_Dashboard.pdf',
        )
    archivos = {
        'sqlite': 'esquema_base_datos_sqlite.sql',
        'postgresql': 'esquema_base_datos_postgresql.sql',
    }
    nombre = archivos.get(str(motor or '').lower())
    if not nombre:
        abort(404)
    ruta = os.path.abspath(os.path.join(current_app.root_path, '..', 'docs', nombre))
    return send_file(
        ruta,
        mimetype='application/sql',
        as_attachment=True,
        download_name=nombre,
    )


@main_bp.route('/documentacion-tecnica')
@documentacion_requerida
def documentacion_tecnica():
    """Abre la documentación técnica para Admin y Full."""
    ruta = os.path.abspath(os.path.join(current_app.root_path, '..', 'docs', 'documentacion_tecnica.html'))
    contenido = Path(ruta).read_text(encoding='utf-8')
    usuario = usuario_actual()
    if usuario and usuario.puede_ver_entrega_desarrollo:
        marcador = '<a class="button" href="/documentacion-tecnica/descargar">'
        acceso_entrega = '<a class="button primary" href="/entrega-desarrollo">Entrega a Desarrollo</a>'
        contenido = contenido.replace(marcador, acceso_entrega + marcador, 1)
    return Response(contenido, content_type='text/html; charset=utf-8')


@main_bp.route('/entrega-desarrollo')
@entrega_desarrollo_requerida
def entrega_desarrollo():
    """Abre el procedimiento de entrega y migración para perfiles autorizados."""
    ruta = os.path.abspath(os.path.join(current_app.root_path, '..', 'docs', 'entrega_desarrollo.html'))
    contenido = Path(ruta).read_text(encoding='utf-8')
    return Response(contenido, content_type='text/html; charset=utf-8')


@main_bp.route('/entrega-desarrollo/descargar')
@entrega_desarrollo_requerida
def descargar_entrega_desarrollo():
    ruta = os.path.abspath(os.path.join(current_app.root_path, '..', 'docs', 'ENTREGA_DESARROLLO.md'))
    return send_file(
        ruta,
        mimetype='text/markdown; charset=utf-8',
        as_attachment=True,
        download_name='ENTREGA_DESARROLLO.md',
    )


@main_bp.route('/entrega-desarrollo/manifiesto')
@entrega_desarrollo_requerida
def descargar_manifiesto_base():
    ruta = os.path.abspath(os.path.join(current_app.root_path, '..', 'docs', 'base_actual_manifest.json'))
    return send_file(
        ruta,
        mimetype='application/json',
        as_attachment=True,
        download_name='base_actual_manifest.json',
    )


@main_bp.route('/entrega-desarrollo/esquema/<motor>')
@entrega_desarrollo_requerida
def descargar_esquema_entrega(motor):
    archivos = {
        'sqlite': 'esquema_base_datos_sqlite.sql',
        'postgresql': 'esquema_base_datos_postgresql.sql',
        'pdf': 'esquema_base_datos.pdf',
    }
    nombre = archivos.get(str(motor or '').lower())
    if not nombre:
        abort(404)
    ruta = os.path.abspath(os.path.join(current_app.root_path, '..', 'docs', nombre))
    return send_file(
        ruta,
        mimetype='application/pdf' if motor == 'pdf' else 'application/sql',
        as_attachment=True,
        download_name='Esquema_Base_Datos_Dashboard.pdf' if motor == 'pdf' else nombre,
    )


# ========== ENDPOINTS API ==========

@main_bp.route('/api/auth/me', methods=['GET'])
def api_auth_me():
    asegurar_administrador_inicial()
    return jsonify({
        'success': True,
        'usuario': usuario_actual_dict(),
        'requiere_setup': requiere_configuracion_web(),
        'csrf_token': get_csrf_token(),
    })


@main_bp.route('/api/auth/login', methods=['POST'])
def api_auth_login():
    data = request.get_json() or {}
    email = normalizar_email(data.get('email'))
    password = str(data.get('password', '') or '')

    segundos = segundos_bloqueo_login(email)
    if segundos:
        return respuesta_login_bloqueado(email, segundos)

    usuario = Usuario.query.filter_by(email=email).first()
    if not usuario or not usuario.activo or not usuario.check_password(password):
        registrar_login_fallido(email)
        segundos = segundos_bloqueo_login(email)
        if segundos:
            return respuesta_login_bloqueado(email, segundos)
        return jsonify({'success': False, 'errores': ['Email o contrasena incorrectos']}), 401

    session.clear()
    session.permanent = True
    session['usuario_id'] = usuario.id
    csrf_token = get_csrf_token()
    limpiar_login_fallido(email)
    return jsonify({'success': True, 'usuario': usuario.to_dict(), 'csrf_token': csrf_token,
                    'requiere_cambio_password': usuario.debe_cambiar_password})


@main_bp.route('/api/auth/logout', methods=['POST'])
def api_auth_logout():
    session.clear()
    return jsonify({'success': True})


def crear_administrador_inicial(data):
    data = {**data, 'rol': 'Admin', 'puesto': 'Administrador'}
    errores = validar_usuario_payload(data, require_password=True)
    if errores:
        return None, errores

    usuario = Usuario(
        nombre=data['nombre'].strip(),
        email=normalizar_email(data['email']),
        rol='Admin',
        puesto='Administrador',
        activo=True,
    )
    usuario.set_password(data['password'])
    db.session.add(usuario)
    db.session.commit()
    return usuario, []


@main_bp.route('/api/usuarios/setup', methods=['POST'])
def api_usuarios_setup():
    """Crea el primer administrador cuando la base aun no tiene usuarios."""
    if not requiere_configuracion_web():
        return jsonify({'success': False, 'errores': ['La configuración inicial desde la web no está disponible']}), 403

    usuario, errores = crear_administrador_inicial(request.get_json() or {})
    if errores:
        return jsonify({'success': False, 'errores': errores}), 400
    session.clear()
    session.permanent = True
    session['usuario_id'] = usuario.id
    csrf_token = get_csrf_token()
    return jsonify({'success': True, 'usuario': usuario.to_dict(), 'csrf_token': csrf_token})


@main_bp.route('/api/usuarios', methods=['GET'])
@admin_requerido
def api_usuarios():
    usuarios = Usuario.query.order_by(Usuario.creado_en.desc()).all()
    return jsonify({'success': True, 'usuarios': [usuario.to_dict() for usuario in usuarios]})


@main_bp.route('/api/usuarios', methods=['POST'])
@admin_requerido
def api_crear_usuario():
    data = request.get_json() or {}
    errores = validar_usuario_payload(data, require_password=True)
    email = normalizar_email(data.get('email'))
    if Usuario.query.filter_by(email=email).first():
        errores.append('Ya existe un usuario con ese email')
    if errores:
        return jsonify({'success': False, 'errores': errores}), 400

    usuario = Usuario(
        nombre=data['nombre'].strip(),
        email=email,
        rol=data.get('rol', 'RMO_OPS').strip(),
        puesto=str(data.get('puesto') or '').strip() or None,
        gerente_asignado=str(data.get('gerente_asignado') or '').strip() or None,
        jefe_site_asignado=str(data.get('jefe_site_asignado') or '').strip() or None,
        permisos_personalizados=serializar_json(normalizar_permisos_usuario(data.get('permisos'))) if data.get('permisos') is not None else None,
        activo=bool(data.get('activo', True)),
        debe_cambiar_password=True,
    )
    if usuario.gerente_asignado:
        usuario.jefe_site_asignado = None
    usuario.set_password(data['password'])
    db.session.add(usuario)
    db.session.flush()
    registrar_historial(
        'creacion',
        'usuario',
        usuario.id,
        f'Usuario creado: {usuario.email}',
        despues=usuario.to_dict(),
    )
    db.session.commit()
    return jsonify({'success': True, 'usuario': usuario.to_dict()})


@main_bp.route('/api/usuarios/<int:usuario_id>', methods=['PATCH'])
@admin_requerido
def api_actualizar_usuario(usuario_id):
    usuario = Usuario.query.get_or_404(usuario_id)
    antes = snapshot_modelo(usuario)
    data = request.get_json() or {}
    errores = []

    if 'nombre' in data:
        nombre = str(data.get('nombre', '')).strip()
        if not nombre:
            errores.append('El nombre es obligatorio')
        else:
            usuario.nombre = nombre
    if 'email' in data:
        email = normalizar_email(data.get('email'))
        existente = Usuario.query.filter(Usuario.email == email, Usuario.id != usuario.id).first()
        if not email or '@' not in email:
            errores.append('El email es obligatorio y debe ser valido')
        elif existente:
            errores.append('Ya existe un usuario con ese email')
        else:
            usuario.email = email
    if 'rol' in data:
        rol = str(data.get('rol', '')).strip()
        if rol not in ROLES_USUARIO:
            errores.append('El rol no es valido')
        else:
            usuario.rol = rol
    for campo in ('puesto', 'gerente_asignado', 'jefe_site_asignado'):
        if campo in data:
            setattr(usuario, campo, str(data.get(campo) or '').strip() or None)
    if usuario.gerente_asignado:
        usuario.jefe_site_asignado = None
    if 'permisos' in data:
        try:
            permisos = normalizar_permisos_usuario(data.get('permisos'))
            usuario.permisos_personalizados = serializar_json(permisos) if permisos is not None else None
        except ValueError as error:
            errores.append(str(error))
    if usuario.puesto and usuario.puesto not in PUESTOS_POR_ROL.get(usuario.rol, ()):
        errores.append('El puesto no corresponde al perfil seleccionado')
    if usuario.rol != 'Full' and not usuario.puesto:
        errores.append('El puesto es obligatorio')
    if 'activo' in data:
        usuario.activo = bool(data.get('activo'))
    if data.get('password'):
        password = str(data.get('password'))
        if len(password) < 8:
            errores.append('La contrasena debe tener al menos 8 caracteres')
        elif password.lower() == password or password.upper() == password or not any(caracter.isdigit() for caracter in password):
            errores.append('La contrasena debe combinar mayusculas, minusculas y numeros')
        else:
            usuario.set_password(password)
            usuario.debe_cambiar_password = True

    if errores:
        return jsonify({'success': False, 'errores': errores}), 400

    despues = snapshot_modelo(usuario)
    cambios = cambios_entre(antes, despues)
    if cambios:
        registrar_historial(
            'edicion',
            'usuario',
            usuario.id,
            f'Usuario actualizado: {usuario.email}',
            antes=antes,
            despues=despues,
            detalle=serializar_json(cambios),
        )
    db.session.commit()
    return jsonify({'success': True, 'usuario': usuario.to_dict()})


@main_bp.route('/api/usuarios/<int:usuario_id>', methods=['DELETE'])
@admin_requerido
def api_eliminar_usuario(usuario_id):
    actual = usuario_actual()
    usuario = Usuario.query.get_or_404(usuario_id)
    data = request.get_json(silent=True) or {}
    if not validar_confirmacion_accion(data):
        return jsonify({'success': False, 'errores': ['La contraseña de confirmación no es válida']}), 403
    if actual and usuario.id == actual.id:
        return jsonify({'success': False, 'errores': ['No podés eliminar tu propia cuenta']}), 400

    antes = usuario.to_dict()
    # La auditoría histórica conserva nombre y email, pero libera la FK para
    # permitir eliminar la cuenta sin perder quién realizó operaciones previas.
    HistorialCambio.query.filter_by(usuario_id=usuario.id).update(
        {'usuario_id': None}, synchronize_session=False,
    )
    registrar_historial(
        'eliminacion', 'usuario', usuario.id,
        f'Usuario eliminado: {usuario.email}',
        antes=antes,
        detalle='Cuenta eliminada definitivamente; su auditoría histórica fue conservada.',
    )
    db.session.delete(usuario)
    db.session.commit()
    return jsonify({'success': True, 'mensaje': f'Usuario eliminado: {antes["email"]}'})


@main_bp.route('/api/historial', methods=['GET'])
@eliminacion_requerida
def api_historial():
    query = HistorialCambio.query
    accion = [valor for valor in request.args.getlist('accion') if valor]
    entidad = [valor for valor in request.args.getlist('entidad') if valor]
    if accion:
        query = query.filter(HistorialCambio.accion.in_(accion))
    if entidad:
        query = query.filter(HistorialCambio.entidad.in_(entidad))
    limite = min(numero_request('limite') or 100, 300)
    items = query.order_by(HistorialCambio.creado_en.desc()).limit(int(limite)).all()
    return jsonify({'success': True, 'historial': [item.to_dict() for item in items]})


@main_bp.route('/api/historial/<int:historial_id>/deshacer', methods=['POST'])
@eliminacion_requerida
def api_deshacer_historial(historial_id):
    item = HistorialCambio.query.get_or_404(historial_id)
    resultado, status = deshacer_item_historial(item)
    return jsonify(resultado), status


def deshacer_item_historial(item):
    if item.accion == 'sincronizacion' and item.entidad == 'seguimiento_personal_dashboard':
        return {'success': False, 'errores': ['Este movimiento acompaña el deshacer de una Proforma y no se puede deshacer por separado']}, 400
    if item.accion == 'deshacer':
        return {'success': False, 'errores': ['Este movimiento ya es un deshacer']}, 400
    if historial_movimiento_deshace(item.id):
        return {'success': False, 'errores': ['Este movimiento ya fue deshecho']}, 400
    entidades_permitidas = ('proyeccion_matriz', 'matriz_precios', 'variables', 'tarifaciones', 'next_gen', 'sites_proyeccion', 'proforma_personal', 'seguimiento_personal', 'seguimiento_personal_aux', 'seguimiento_personal_cierre', 'seguimiento_personal_dashboard', 'dotaciones_clientes_mensuales', 'graficos_dotaciones_mensuales', 'dashboard_operativo', 'historico_cliente', 'ratio_eli_mensual', 'ratio_eli_ii_mensual')
    if item.entidad not in entidades_permitidas:
        return {'success': False, 'errores': ['Este tipo de movimiento todavía no admite deshacer']}, 400

    antes = item._json(item.antes) or {}
    despues = item._json(item.despues) or {}
    antes_snapshots = lista_snapshots_historial(antes)
    despues_snapshots = lista_snapshots_historial(despues)

    if item.entidad == 'seguimiento_personal_dashboard':
        mes = mes_valido(item.entidad_id)
        if not mes:
            return {'success': False, 'errores': ['No se pudo identificar el mes publicado']}, 400
        actuales = query_reemplazo_personal_mes({'mes': mes}).all()
        tipos_publicados = despues.get('tipos_proforma')
        if tipos_publicados:
            grupos = set(despues.get('grupos_dashboard') or set().union(*(grupos_dashboard_tipo_proforma(tipo) for tipo in tipos_publicados)))
            actuales = [fila for fila in actuales if normalizar_tipo_negocio_personal(fila.cliente, fila.tipo_negocio, fila.campania) in grupos]
        for registro in actuales:
            db.session.delete(registro)
        db.session.flush()
        for snapshot in antes_snapshots:
            if not snapshot:
                continue
            datos = dict(snapshot)
            datos['_importacion_directa_personal'] = True
            crear_registro_facturacion(
                datos,
                exigir_configuracion_valor_hora=False,
                preservar_facturado_manual=True,
            )
        registrar_historial(
            'deshacer', item.entidad, mes,
            f'Deshacer movimiento #{item.id}: {item.resumen}', antes=despues, despues=antes,
        )
        db.session.commit()
        return {
            'success': True,
            'mensaje': f'Movimiento #{item.id} deshecho: se restauraron {len(antes_snapshots)} fila(s) de Personal para {mes}',
        }, 200

    if item.entidad == 'seguimiento_personal_aux':
        importacion = db.session.get(SeguimientoPersonalImportacion, int(item.entidad_id)) if str(item.entidad_id or '').isdigit() else None
        if not importacion:
            return {'success': False, 'errores': ['La configuración de seguimiento ya no existe']}, 404
        contenido = contenido_seguimiento_personal(importacion)
        ajustes = contenido.setdefault('ajustes_aux_normalizacion', {})
        for clave, valor_anterior in antes.items():
            if valor_anterior is None:
                ajustes.pop(clave, None)
            else:
                ajustes[clave] = valor_anterior
        importacion.contenido_hojas = zlib.compress(
            json.dumps(contenido, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 9,
        )
        registrar_historial(
            'deshacer', item.entidad, item.entidad_id,
            f'Deshacer movimiento #{item.id}: {item.resumen}', antes=despues, despues=antes,
        )
        db.session.commit()
        return {'success': True, 'mensaje': f'Movimiento #{item.id} deshecho: correspondencias de Aux restauradas'}, 200

    if item.entidad == 'seguimiento_personal_cierre':
        cierres_movimiento = despues.get('lotes_modificados', despues.get('cierres_trafico_importados') or [])
        try:
            restaurado = restaurar_dashboard_asociado_historial(item.id)
        except ValueError as error:
            db.session.rollback()
            return {'success': False, 'errores': [str(error)]}, 400
        if not restaurado:
            alcances_cierre = {(str(cierre.get('periodo') or ''), cierre.get('tipo_proforma'))
                               for cierre in cierres_movimiento}
            for posterior in HistorialCambio.query.filter(
                HistorialCambio.entidad == 'seguimiento_personal_dashboard',
                HistorialCambio.accion == 'sincronizacion', HistorialCambio.id > item.id,
            ).all():
                datos_posteriores = posterior._json(posterior.despues) or {}
                tipo = datos_posteriores.get('tipo_proforma')
                periodo = str(posterior.entidad_id or '').replace('-', '')
                origen = datos_posteriores.get('origen_historial_id')
                if ((periodo, tipo) in alcances_cierre or (periodo, None) in alcances_cierre) and (
                    not origen or not historial_movimiento_deshace(origen)
                ):
                    db.session.rollback()
                    return {'success': False, 'errores': ['Este cierre se utilizó después para actualizar el dashboard. Deshaga primero esa Proforma o actualización posterior.']}, 400
        importacion_id = antes.get('importacion_id') or despues.get('importacion_id') or item.entidad_id
        importacion = db.session.get(SeguimientoPersonalImportacion, int(importacion_id)) if str(importacion_id or '').isdigit() else None
        if not importacion:
            return {'success': False, 'errores': ['La configuración de seguimiento ya no existe']}, 404
        contenido = contenido_seguimiento_personal(importacion)
        ajustes = contenido.setdefault('ajustes_auxiliar_horas', {})
        for clave, valor_anterior in (antes.get('ajustes') or {}).items():
            if valor_anterior is None:
                ajustes.pop(clave, None)
            else:
                ajustes[clave] = valor_anterior
        claves_restauradas = set((antes.get('ajustes') or {}).keys())
        for clave, ajuste in list(ajustes.items()):
            if clave in claves_restauradas:
                continue
            if any(
                str(ajuste.get('periodo') or '') == str(cierre.get('periodo') or '')
                and normalizar_header(ajuste.get('campania')) == normalizar_header(detalle.get('campania'))
                and normalizar_header(ajuste.get('tipo_vh')) == normalizar_header(detalle.get('tipo_vh'))
                for cierre in cierres_movimiento
                for detalle in (cierre.get('detalle') or [])
            ):
                ajustes.pop(clave, None)
        if 'lotes_modificados' in despues:
            vigentes = contenido.get('cierres_trafico_importados') or []
            for lote in cierres_movimiento:
                if not any(c.get('periodo') == lote.get('periodo') and c.get('fecha') == lote.get('fecha')
                           and c.get('archivo') == lote.get('archivo') for c in vigentes):
                    db.session.rollback()
                    return {'success': False, 'errores': ['Deshaga primero el reemplazo posterior de este cierre.']}, 400
            contenido['cierres_trafico_importados'] = [
                c for c in vigentes if not any(c.get('periodo') == lote.get('periodo')
                and c.get('fecha') == lote.get('fecha') and c.get('archivo') == lote.get('archivo') for lote in cierres_movimiento)
            ] + (antes.get('lotes_reemplazados') or [])
        elif 'cierres_trafico_importados' in antes:
            contenido['cierres_trafico_importados'] = antes['cierres_trafico_importados']
        contenido.pop('periodos_definitivos_auxiliar', None)
        importacion.contenido_hojas = zlib.compress(
            json.dumps(contenido, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 9,
        )
        registrar_historial(
            'deshacer', item.entidad, str(importacion.id),
            f'Deshacer movimiento #{item.id}: {item.resumen}', antes=despues, despues=antes,
        )
        db.session.commit()
        return {'success': True, 'mensaje': f'Movimiento #{item.id} deshecho: cierre de tráfico retirado'}, 200

    if item.entidad == 'seguimiento_personal':
        importacion_id = despues.get('id') or item.entidad_id
        importacion = db.session.get(SeguimientoPersonalImportacion, int(importacion_id)) if str(importacion_id or '').isdigit() else None
        if importacion:
            db.session.delete(importacion)
        registrar_historial(
            'deshacer', item.entidad, str(importacion_id or ''),
            f'Deshacer movimiento #{item.id}: {item.resumen}', antes=despues, despues=antes,
        )
        db.session.commit()
        return {'success': True, 'mensaje': f'Movimiento #{item.id} deshecho: importación eliminada'}, 200

    if item.entidad == 'proforma_personal':
        try:
            dashboard_restaurado = restaurar_dashboard_asociado_historial(item.id)
        except ValueError as error:
            db.session.rollback()
            return {'success': False, 'errores': [str(error)]}, 400
        era_definitiva = any(snapshot and snapshot.get('estado_proforma') == 'Definitiva' for snapshot in despues_snapshots)
        periodos_afectados = {
            snapshot['periodo'] for snapshot in antes_snapshots + despues_snapshots
            if snapshot and snapshot.get('periodo')
        }
        snapshots_con_tipo = [snapshot for snapshot in antes_snapshots + despues_snapshots if snapshot and snapshot.get('tipo_proforma')]
        if snapshots_con_tipo:
            alcances = {
                (snapshot.get('tipo_proforma') or 'Masivo', snapshot.get('periodo'))
                for snapshot in snapshots_con_tipo if snapshot.get('periodo')
            }
            if not era_definitiva and any(
                ProformaPersonal.query.filter_by(tipo_proforma=tipo, periodo=periodo, estado_proforma='Definitiva').first()
                for tipo, periodo in alcances
            ):
                db.session.rollback()
                return {'success': False, 'errores': ['Primero deshaga la Proforma definitiva vigente de ese tipo y período.']}, 400
            for tipo_proforma, periodo in alcances:
                ProformaPersonal.query.filter_by(
                    tipo_proforma=tipo_proforma, periodo=periodo,
                ).delete(synchronize_session=False)
            db.session.flush()
            for snapshot in antes_snapshots:
                if not snapshot:
                    continue
                restaurada = ProformaPersonal()
                restaurar_proforma_personal_snapshot(restaurada, snapshot)
                db.session.add(restaurada)
            db.session.flush()
            limpiar_seguimiento_al_deshacer_proforma(antes_snapshots + despues_snapshots)
            try:
                if not dashboard_restaurado and not era_definitiva:
                    sincronizar_dashboard_al_deshacer_proforma(periodos_afectados, alcances)
            except ValueError as error:
                db.session.rollback()
                return {'success': False, 'errores': [str(error)]}, 400
            registrar_historial(
                'deshacer', item.entidad, item.entidad_id,
                f'Deshacer movimiento #{item.id}: {item.resumen}', antes=despues, despues=antes,
            )
            db.session.commit()
            return {
                'success': True,
                'mensaje': f'Movimiento #{item.id} deshecho: se restauraron {len(antes_snapshots)} fila(s) del lote anterior',
            }, 200
        cantidad = max(len(antes_snapshots), len(despues_snapshots))
        restauradas = 0
        eliminadas = 0
        for indice in range(cantidad):
            snapshot_antes = antes_snapshots[indice] if indice < len(antes_snapshots) else None
            snapshot_despues = despues_snapshots[indice] if indice < len(despues_snapshots) else None
            actual = buscar_proforma_personal_snapshot(snapshot_despues) or buscar_proforma_personal_snapshot(snapshot_antes)
            if snapshot_antes:
                if not actual:
                    actual = ProformaPersonal()
                    db.session.add(actual)
                restaurar_proforma_personal_snapshot(actual, snapshot_antes)
                restauradas += 1
            elif actual:
                db.session.delete(actual)
                eliminadas += 1
        db.session.flush()
        limpiar_seguimiento_al_deshacer_proforma(antes_snapshots + despues_snapshots)
        try:
            if not dashboard_restaurado and not era_definitiva:
                sincronizar_dashboard_al_deshacer_proforma(periodos_afectados)
        except ValueError as error:
            db.session.rollback()
            return {'success': False, 'errores': [str(error)]}, 400
        registrar_historial(
            'deshacer', item.entidad, item.entidad_id,
            f'Deshacer movimiento #{item.id}: {item.resumen}', antes=despues, despues=antes,
        )
        db.session.commit()
        return {
            'success': True,
            'mensaje': f'Movimiento #{item.id} deshecho: {restauradas} restaurada(s) y {eliminadas} nueva(s) eliminada(s)',
        }, 200

    if item.entidad == 'ratio_eli_ii_mensual':
        snapshots = [snapshot for snapshot in antes_snapshots + despues_snapshots if snapshot]
        fechas = {datetime.strptime(s['fecha'], '%Y-%m-%d').date() for s in snapshots if s.get('fecha')}
        for actual in RatioEliIIMensual.query.filter(RatioEliIIMensual.fecha.in_(fechas)).all():
            db.session.delete(actual)
        db.session.flush()
        for snapshot in antes_snapshots:
            db.session.add(RatioEliIIMensual(
                fecha=datetime.strptime(snapshot['fecha'], '%Y-%m-%d').date(),
                operaciones=parse_numero(snapshot.get('operaciones')), staff=parse_numero(snapshot.get('staff')),
                operaciones_importe=parse_numero(snapshot.get('operaciones_importe')),
                staff_importe=parse_numero(snapshot.get('staff_importe')),
            ))
        registrar_historial('deshacer', item.entidad, item.entidad_id,
                            f'Deshacer movimiento #{item.id}: {item.resumen}', antes=despues, despues=antes)
        db.session.commit()
        return {'success': True, 'mensaje': f'Movimiento #{item.id} deshecho'}, 200

    if item.entidad == 'ratio_eli_mensual':
        snapshots = [snapshot for snapshot in antes_snapshots + despues_snapshots if snapshot]
        fechas = {
            datetime.strptime(snapshot['fecha'], '%Y-%m-%d').date()
            for snapshot in snapshots if snapshot.get('fecha')
        }
        for actual in RatioEliMensual.query.filter(RatioEliMensual.fecha.in_(fechas)).all():
            db.session.delete(actual)
        db.session.flush()
        for snapshot in antes_snapshots:
            if snapshot:
                db.session.add(RatioEliMensual(
                    fecha=datetime.strptime(snapshot['fecha'], '%Y-%m-%d').date(),
                    requerido=parse_numero(snapshot.get('requerido')),
                    staff=parse_numero(snapshot.get('staff')),
                ))
        registrar_historial('deshacer', item.entidad, item.entidad_id,
                            f'Deshacer movimiento #{item.id}: {item.resumen}', antes=despues, despues=antes)
        db.session.commit()
        return {'success': True, 'mensaje': f'Movimiento #{item.id} deshecho'}, 200

    if item.entidad == 'graficos_dotaciones_mensuales':
        snapshots = antes_snapshots + despues_snapshots
        fechas = {datetime.strptime(snapshot['fecha'], '%Y-%m-%d').date() for snapshot in snapshots if snapshot and snapshot.get('fecha')}
        for actual in GraficoDotacionMensual.query.filter(GraficoDotacionMensual.fecha.in_(fechas)).all():
            db.session.delete(actual)
        db.session.flush()
        for snapshot in antes_snapshots:
            db.session.add(GraficoDotacionMensual(
                fecha=datetime.strptime(snapshot['fecha'], '%Y-%m-%d').date(),
                dotacion_requerida=parse_numero(snapshot.get('dotacion_requerida')),
                activa_sl=parse_numero(snapshot.get('activa_sl')),
                activa_ba=parse_numero(snapshot.get('activa_ba')),
            ))
        registrar_historial('deshacer', item.entidad, item.entidad_id,
                            f'Deshacer movimiento #{item.id}: {item.resumen}', antes=despues, despues=antes)
        db.session.commit()
        return {'success': True, 'mensaje': f'Movimiento #{item.id} deshecho'}, 200

    if item.entidad == 'dotaciones_clientes_mensuales':
        snapshots = antes_snapshots + despues_snapshots
        fechas = {
            datetime.strptime(snapshot['fecha'], '%Y-%m-%d').date()
            for snapshot in snapshots if snapshot and snapshot.get('fecha')
        }
        if not fechas:
            return {'success': False, 'errores': ['El movimiento no contiene un mes restaurable']}, 400
        actuales = DotacionClienteMensual.query.filter(DotacionClienteMensual.fecha.in_(fechas)).all()
        for actual in actuales:
            db.session.delete(actual)
        db.session.flush()
        for snapshot in antes_snapshots:
            db.session.add(DotacionClienteMensual(
                cliente=snapshot.get('cliente') or '',
                fecha=datetime.strptime(snapshot['fecha'], '%Y-%m-%d').date(),
                dotacion=parse_numero(snapshot.get('dotacion')),
            ))
        registrar_historial(
            'deshacer', item.entidad, item.entidad_id,
            f'Deshacer movimiento #{item.id}: {item.resumen}',
            antes=despues, despues=antes,
        )
        db.session.commit()
        return {'success': True, 'mensaje': f'Movimiento #{item.id} deshecho; se restauraron {len(antes_snapshots)} filas'}, 200

    if item.entidad == 'dashboard_operativo':
        snapshots = [snapshot for snapshot in antes_snapshots + despues_snapshots if snapshot]
        claves = {(snapshot.get('mes'), snapshot.get('cliente'), snapshot.get('campania')) for snapshot in snapshots}
        for mes, cliente, campania in claves:
            actual = DashboardOperativo.query.filter_by(mes=mes, cliente=cliente, campania=campania).first()
            if actual:
                db.session.delete(actual)
        db.session.flush()
        for snapshot in antes_snapshots:
            if snapshot:
                db.session.add(DashboardOperativo(
                    year=snapshot.get('year') or int(snapshot['mes'][:4]), mes=snapshot['mes'],
                    cliente=snapshot['cliente'], campania=snapshot['campania'],
                    datos=json.dumps(snapshot.get('datos') or {}, ensure_ascii=False),
                    bajas_manual=parse_numero(snapshot.get('bajas_manual') or 0),
                ))
        registrar_historial('deshacer', item.entidad, item.entidad_id,
                            f'Deshacer movimiento #{item.id}: {item.resumen}', antes=despues, despues=antes)
        db.session.commit()
        return {'success': True, 'mensaje': f'Movimiento #{item.id} deshecho'}, 200

    if item.entidad == 'historico_cliente':
        snapshot = antes_snapshots[0] if antes_snapshots else antes
        actual = HistoricoClienteMensual.query.get(item.entidad_id)
        if not actual:
            return {'success': False, 'errores': ['El registro histórico ya no existe']}, 404
        actual.pagadas = snapshot.get('pagadas')
        actual.logueo = snapshot.get('logueo')
        registrar_historial('deshacer', item.entidad, item.entidad_id,
                            f'Deshacer movimiento #{item.id}: {item.resumen}', antes=despues, despues=antes)
        db.session.commit()
        return {'success': True, 'mensaje': f'Movimiento #{item.id} deshecho'}, 200

    cantidad = max(len(antes_snapshots), len(despues_snapshots))

    for indice in range(cantidad):
        antes_snapshot = antes_snapshots[indice] if indice < len(antes_snapshots) else None
        despues_snapshot = despues_snapshots[indice] if indice < len(despues_snapshots) else None
        if item.entidad == 'matriz_precios':
            actual = buscar_precio_snapshot(despues_snapshot) or buscar_precio_snapshot(antes_snapshot)
        elif item.entidad == 'variables':
            actual = buscar_variable_snapshot(despues_snapshot) or buscar_variable_snapshot(antes_snapshot)
        elif item.entidad == 'tarifaciones':
            actual = buscar_tarifacion_snapshot(despues_snapshot) or buscar_tarifacion_snapshot(antes_snapshot)
        elif item.entidad == 'next_gen':
            actual = buscar_next_gen_snapshot(despues_snapshot) or buscar_next_gen_snapshot(antes_snapshot)
        elif item.entidad == 'sites_proyeccion':
            actual = buscar_site_proyeccion_snapshot(despues_snapshot) or buscar_site_proyeccion_snapshot(antes_snapshot)
        else:
            actual = buscar_proyeccion_snapshot(despues_snapshot) or buscar_proyeccion_snapshot(antes_snapshot)
        if antes_snapshot:
            if not actual:
                if item.entidad == 'matriz_precios':
                    actual = ProyeccionPrecio()
                elif item.entidad == 'variables':
                    actual = VariableCampania()
                elif item.entidad == 'tarifaciones':
                    actual = TarifacionCampania()
                elif item.entidad == 'next_gen':
                    snapshot_base = antes_snapshot or despues_snapshot or {}
                    actual = NextGenDolar() if snapshot_base.get('tipo_registro') == 'dolar' else NextGenProducto()
                elif item.entidad == 'sites_proyeccion':
                    actual = SiteProyeccion()
                else:
                    actual = ProyeccionMatriz()
                db.session.add(actual)
            if item.entidad == 'matriz_precios':
                restaurar_precio_snapshot(actual, antes_snapshot)
            elif item.entidad == 'variables':
                restaurar_variable_snapshot(actual, antes_snapshot)
            elif item.entidad == 'tarifaciones':
                restaurar_tarifacion_snapshot(actual, antes_snapshot)
            elif item.entidad == 'next_gen':
                restaurar_next_gen_snapshot(actual, antes_snapshot)
            elif item.entidad == 'sites_proyeccion':
                restaurar_site_proyeccion_snapshot(actual, antes_snapshot)
            else:
                restaurar_proyeccion_snapshot(actual, antes_snapshot)
        elif actual:
            db.session.delete(actual)

    registrar_historial(
        'deshacer',
        item.entidad,
        item.entidad_id,
        f'Deshacer movimiento #{item.id}: {item.resumen}',
        antes=despues,
        despues=antes,
    )
    db.session.flush()
    errores_validacion = []
    for indice in range(cantidad):
        antes_snapshot = antes_snapshots[indice] if indice < len(antes_snapshots) else None
        despues_snapshot = despues_snapshots[indice] if indice < len(despues_snapshots) else None
        if item.entidad == 'matriz_precios':
            existe_antes = existe_precio_snapshot(antes_snapshot)
            existe_despues = existe_precio_snapshot(despues_snapshot)
        elif item.entidad == 'variables':
            existe_antes = existe_variable_snapshot(antes_snapshot)
            existe_despues = existe_variable_snapshot(despues_snapshot)
        elif item.entidad == 'tarifaciones':
            existe_antes = existe_tarifacion_snapshot(antes_snapshot)
            existe_despues = existe_tarifacion_snapshot(despues_snapshot)
        elif item.entidad == 'next_gen':
            existe_antes = existe_next_gen_snapshot(antes_snapshot)
            existe_despues = existe_next_gen_snapshot(despues_snapshot)
        elif item.entidad == 'sites_proyeccion':
            existe_antes = existe_site_proyeccion_snapshot(antes_snapshot)
            existe_despues = existe_site_proyeccion_snapshot(despues_snapshot)
        else:
            existe_antes = existe_proyeccion_snapshot(antes_snapshot)
            existe_despues = existe_proyeccion_snapshot(despues_snapshot)
        if antes_snapshot and not existe_antes:
            errores_validacion.append(f'No se pudo restaurar {antes_snapshot.get("cliente")} / {antes_snapshot.get("campania")} / {antes_snapshot.get("mes")}')
        if not antes_snapshot and despues_snapshot and existe_despues:
            errores_validacion.append(f'No se pudo eliminar {despues_snapshot.get("cliente")} / {despues_snapshot.get("campania")} / {despues_snapshot.get("mes")}')
    if errores_validacion:
        db.session.rollback()
        return {'success': False, 'errores': errores_validacion}, 500
    db.session.commit()
    return {'success': True, 'mensaje': f'Movimiento #{item.id} deshecho'}, 200


@main_bp.route('/api/cargar', methods=['POST'])
@carga_requerida
def api_cargar():
    """Endpoint para cargar datos de facturación"""
    data = request.get_json() or {}
    data['cliente'] = data.get('cliente', '').strip()
    data['gerente'] = data.get('gerente', '').strip()
    data['jefe_site'] = data.get('jefe_site', '').strip()
    data['campania'] = data.get('campania', '').strip()
    data['subcampania'] = data.get('subcampania', '').strip()
    data['mes'] = data.get('mes', '').strip()
    data['es_next_gen'] = bool(data.get('es_next_gen'))
    if data['es_next_gen']:
        nombre_next_gen = data['cliente']
        data.update({
            'gerente': 'NextGen',
            'jefe_site': 'NextGen',
            'campania': nombre_next_gen,
            'subcampania': nombre_next_gen,
            'tipo_negocio': 'NextGen',
            'tipo_jornada': 'NextGen',
        })
    # Validaciones
    errores = []
    tipo_jornada = normalizar_tipo_vh(data.get('tipo_jornada'))
    sin_restriccion_horas = tipo_jornada == TIPO_VH_PERSONAL_COBRANZAS
    
    if not data.get('fecha'):
        errores.append('La fecha es obligatoria')
    if not data.get('mes'):
        errores.append('El mes de facturacion es obligatorio')
    elif not mes_valido(data.get('mes')):
        errores.append('El mes de facturacion no es valido')
    if not data.get('cliente'):
        errores.append('El cliente es obligatorio')
    if not data.get('tipo_jornada') and not data['es_next_gen']:
        errores.append('El tipo de VH es obligatorio')
    # Validar gerente
    if not data.get('gerente') and not data['es_next_gen']:
        errores.append('El gerente es obligatorio')
    if not data.get('jefe_site') and not data['es_next_gen']:
        errores.append('El jefe de site es obligatorio')
    if not data.get('campania') and not data['es_next_gen']:
        errores.append('La campaña es obligatoria')
    if not data.get('subcampania') and not data['es_next_gen']:
        errores.append('La sub campaña es obligatoria')
    if data.get('cliente') and data.get('campania'):
        try:
            aplicar_excepcion_calculo(data)
        except ValueError as error:
            errores.append(str(error))
    
    try:
        horas_objetivo = parse_numero(data.get('horas_objetivo'))
        horas_facturadas = parse_numero(data.get('horas_facturadas'))
        horas_penalizadas = parse_numero(data.get('horas_penalizadas'))
        valor_hora = parse_numero(data.get('valor_hora'))
        valor_hora_objetivo = parse_numero(data.get('valor_hora_objetivo', valor_hora))
        importe_fijo = parse_numero(data.get('importe_fijo')) if data.get('importe_fijo') not in (None, '') else None
        variable_objetivo = parse_numero(data.get('variable_objetivo'))
        variable_productivo = parse_numero(data.get('variable_productivo'))
    except ValueError:
        errores.append('Hay valores numéricos con formato inválido')
        horas_objetivo = horas_facturadas = horas_penalizadas = valor_hora = valor_hora_objetivo = 0
        importe_fijo = None
        variable_objetivo = 0
        variable_productivo = 0
    
    if horas_objetivo < 0:
        errores.append('Las horas objetivo no pueden ser negativas')
    if horas_facturadas < 0:
        errores.append('Las horas facturadas no pueden ser negativas')
    if horas_penalizadas < 0:
        errores.append('Las horas penalizadas no pueden ser negativas')
    if not sin_restriccion_horas and horas_penalizadas > horas_facturadas:
        errores.append('Las horas penalizadas no pueden superar las horas facturadas')
    if not data['es_next_gen'] and not sin_restriccion_horas and valor_hora <= 0:
        errores.append('El valor hora debe ser mayor a 0')
    if not data['es_next_gen'] and not sin_restriccion_horas and valor_hora_objetivo <= 0:
        errores.append('El valor hora objetivo debe ser mayor a 0')
    if importe_fijo is not None and importe_fijo < 0:
        errores.append('El importe fijo facturado no puede ser negativo')
    if variable_objetivo < 0:
        errores.append('Variable Objetivo no puede ser negativo')
    if tipo_jornada and tipo_jornada not in TIPOS_VH and not data['es_next_gen']:
        errores.append(f'El tipo de VH "{data.get("tipo_jornada", "")}" no es válido')
    
    errores.extend(validar_justificaciones(data))

    if errores:
        return jsonify({'success': False, 'errores': errores}), 400
    
    try:
        nuevo_registro = crear_registro_facturacion(data)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'mensaje': f'Datos cargados para {nuevo_registro.mes} con fecha de carga {nuevo_registro.fecha.strftime("%d/%m/%Y")}',
            'id': nuevo_registro.id,
            'mes': nuevo_registro.mes,
            'fecha': nuevo_registro.fecha.isoformat(),
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'errores': [str(e)]}), 500


@main_bp.route('/api/datos', methods=['GET'])
@login_requerido
def api_datos():
    """Endpoint para obtener datos filtrados por mes, cliente y gerente"""
    query = aplicar_filtros(Facturacion2026.query, **filtros_request())
    registros = query.order_by(Facturacion2026.fecha.desc()).all()

    return jsonify({
        'success': True,
        'data': [r.to_dict() for r in registros]
    })


@main_bp.route('/api/justificaciones', methods=['GET'])
@login_requerido
def api_justificaciones():
    """Listado de justificaciones de bonos, penalizaciones y otros."""
    registros = aplicar_filtros(
        Facturacion2026.query,
        **filtros_request()
    ).order_by(Facturacion2026.fecha.desc()).all()

    items = []
    for registro in registros:
        for justificacion in registro.justificaciones:
            item = justificacion.to_dict()
            item.update({
                'fecha': registro.fecha.isoformat() if registro.fecha else None,
                'mes': registro.mes,
                'cliente': registro.cliente,
                'gerente': registro.gerente,
                'jefe_site': registro.jefe_site,
                'campania': registro.campania,
                'subcampania': registro.subcampania,
                'tipo_jornada': registro.tipo_jornada,
            })
            items.append(item)

    return jsonify({'success': True, 'data': items})


@main_bp.route('/api/datos/<int:registro_id>', methods=['PUT'])
@edicion_requerida
def api_actualizar_dato(registro_id):
    data = request.get_json() or {}
    if not validar_confirmacion_accion(data):
        return jsonify({'success': False, 'errores': ['La confirmacion no es valida']}), 403

    registro = Facturacion2026.query.get_or_404(registro_id)
    antes = snapshot_modelo(registro)
    data['es_next_gen'] = bool(data.get('es_next_gen') or registro.es_next_gen)
    if data['es_next_gen']:
        nombre_next_gen = str(data.get('cliente') or registro.cliente).strip()
        data.update(gerente='NextGen', jefe_site='NextGen', campania=nombre_next_gen,
                    subcampania=nombre_next_gen, tipo_negocio='NextGen', tipo_jornada='NextGen')
    preparar_payload_edicion_facturacion(registro, data)
    errores = validar_payload_facturacion(data, exigir_configuracion_valor_hora=False)
    errores.extend(validar_justificaciones(data))
    if errores:
        return jsonify({'success': False, 'errores': errores}), 400

    try:
        fecha = datetime.strptime(data['fecha'], '%Y-%m-%d').date()
        registro.fecha = fecha
        registro.mes = mes_valido(data.get('mes'))
        registro.cliente = data['cliente'].strip()
        registro.gerente = data['gerente'].strip()
        registro.jefe_site = data['jefe_site'].strip()
        registro.campania = data['campania'].strip()
        registro.subcampania = data['subcampania'].strip()
        registro.tipo_negocio = str(data.get('tipo_negocio') or '').strip() or None
        registro.es_next_gen = bool(data.get('es_next_gen'))
        registro.tipo_jornada = normalizar_tipo_vh(data['tipo_jornada'])
        registro.horas_objetivo = parse_numero(data.get('horas_objetivo'))
        registro.horas_facturadas = parse_numero(data.get('horas_facturadas'))
        registro.horas_penalizadas = parse_numero(data.get('horas_penalizadas'))
        registro.valor_hora_objetivo = parse_numero(data.get('valor_hora_objetivo') or data.get('valor_hora'))
        registro.valor_hora = parse_numero(data.get('valor_hora'))
        registro.tarifacion = parse_numero(data.get('tarifacion')) if data.get('tarifacion') not in (None, '') else None
        registro.importe_fijo = parse_numero(data.get('importe_fijo')) if data.get('importe_fijo') not in (None, '') else None
        registro.variable_objetivo = parse_numero(data.get('variable_objetivo'))
        registro.variable_productivo = parse_numero(data.get('variable_productivo'))
        registro.bonos = float(data.get('bonos', 0) or 0)
        registro.penalizaciones = normalizar_importe_ajuste('penalizaciones', data.get('penalizaciones'))
        registro.netx_gen = float(data.get('netx_gen', 0) or 0)
        registro.otros = float(data.get('otros', 0) or 0)
        # Los controles del libro son una fotografía. Al editar una fila,
        # las vistas deben recalcular con los componentes que eligió el usuario.
        registro.control_objetivo_horas = None
        registro.mes_apertura_origen = None
        registro.control_facturado_horas = None
        registro.control_variable_productivo = None
        registro.control_penalizaciones_bonos = None
        registro.control_objetivo_total = None
        guardar_justificaciones(registro, data)
        # Control edita los componentes del total. Los totales manuales traídos
        # por una importación anterior no deben congelar ni ocultar el cambio.
        registro.total_facturado_manual = None
        registro.control_total_facturado = None
        asegurar_asignacion_desde_registro(registro)
        despues = snapshot_modelo(registro)
        cambios = cambios_entre(antes, despues)
        if cambios:
            registrar_historial(
                'edicion',
                'facturacion',
                registro.id,
                f'Facturacion editada: {registro.cliente} / {registro.mes}',
                antes=antes,
                despues=despues,
                detalle=serializar_json(cambios),
            )
        db.session.commit()
        return jsonify({'success': True, 'mensaje': 'Registro actualizado', 'data': registro.to_dict()})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'errores': [str(e)]}), 500


@main_bp.route('/api/datos/<int:registro_id>', methods=['DELETE'])
@eliminacion_requerida
def api_eliminar_dato(registro_id):
    data = request.get_json() or {}
    if not validar_confirmacion_accion(data):
        return jsonify({'success': False, 'errores': ['La confirmacion no es valida']}), 403

    registro = Facturacion2026.query.get_or_404(registro_id)
    antes = snapshot_modelo(registro)
    registrar_historial(
        'eliminacion',
        'facturacion',
        registro.id,
        f'Facturacion eliminada: {registro.cliente} / {registro.mes}',
        antes=antes,
        detalle=f"Se elimino el registro de {registro.cliente} correspondiente a {registro.mes}.",
    )
    db.session.delete(registro)
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Registro eliminado'})


@main_bp.route('/api/resumen', methods=['GET'])
@login_requerido
def api_resumen():
    """Endpoint para resumen mensual"""
    filtros = filtros_request()
    
    query = db.session.query(
        Facturacion2026.mes,
        func.sum(Facturacion2026.horas_objetivo).label('horas_objetivo'),
        func.sum(Facturacion2026.horas_facturadas).label('horas_facturadas'),
        func.sum(Facturacion2026.bonos).label('bonos'),
        func.sum(Facturacion2026.netx_gen).label('netx_gen'),
        func.sum(Facturacion2026.otros).label('otros')
    )
    
    query = aplicar_filtros(query, **filtros)
    
    resultados = query.group_by(Facturacion2026.mes).order_by(Facturacion2026.mes).all()
    
    resumen = []
    for r in resultados:
        # Calcular totales usando la lógica del modelo
        registros_mes = aplicar_filtros(
            Facturacion2026.query,
            mes=r.mes,
            cliente=filtros['cliente'],
            gerente=filtros['gerente'],
            jefe_site=filtros['jefe_site'],
            campania=filtros['campania'],
            subcampania=filtros['subcampania'],
            tipo_negocio=filtros['tipo_negocio']
        ).all()
        
        resumen_mes = resumen_dashboard(registros_mes)
        
        resumen.append({
            'mes': r.mes,
            **resumen_mes
        })
    
    return jsonify({
        'success': True,
        'resumen': resumen
    })


def horas_resumen_por_mes(year):
    """Fuente única de Alcance Hs. para Resumen de horas y Reloj."""
    facturacion = facturacion_por_anio(Facturacion2026.query, year).order_by(Facturacion2026.mes).all()
    facturacion_por_mes = {}
    for item in facturacion:
        valores = facturacion_por_mes.setdefault(item.mes, {'requerido': 0.0, 'realizado': 0.0})
        valores['requerido'] += float(item.horas_objetivo or 0)
        valores['realizado'] += float(item.horas_facturadas or 0)

    historico = HistoricoClienteMensual.query.filter_by(year=year).order_by(
        HistoricoClienteMensual.mes, HistoricoClienteMensual.cliente
    ).all()
    if historico:
        por_mes = {}
        for item in historico:
            if item.mes in facturacion_por_mes:
                continue
            base = item.base_dict()
            valores = por_mes.setdefault(item.mes, {'requerido': 0.0, 'realizado': 0.0})
            valores['requerido'] += float(base.get('horas_requeridas') or 0)
            valores['realizado'] += float(base.get('horas_realizadas') or 0)
        if por_mes:
            marcas = [item.actualizado_en for item in historico if item.mes in por_mes and item.actualizado_en]
            fuente = 'historico_y_facturacion' if facturacion_por_mes else 'historico_clientes_mensuales'
            return {**por_mes, **facturacion_por_mes}, fuente, max(marcas, default=None)

    return facturacion_por_mes, 'facturacion_anio', None


def aplicar_horas_resumen(metricas, horas):
    """Alinea el bloque operativo con las horas del cierre mensual oficial."""
    resultado = dict(metricas)
    requerido = round(float(horas.get('requerido') or 0), 2)
    realizado = round(float(horas.get('realizado') or 0), 2)
    porcentaje = round(realizado / requerido * 100, 2) if requerido else 0
    resultado.update({
        'horas_objetivo': requerido,
        'horas_facturadas': realizado,
        'horas_netas_facturadas': realizado,
        'desvio_horas': round(realizado - requerido, 2),
        'porcentaje_cumplimiento_horas': porcentaje,
        'porcentaje_cumplimiento_logueo': porcentaje,
        'porcentaje_cumplimiento_horas_adh': porcentaje,
    })
    return resultado


def sumar_horas_resumen(por_mes, meses=None):
    claves = set(meses) if meses is not None else set(por_mes)
    return {
        'requerido': sum(valores['requerido'] for mes, valores in por_mes.items() if mes in claves),
        'realizado': sum(valores['realizado'] for mes, valores in por_mes.items() if mes in claves),
    }


def medicion_reloj(year, por_mes, fuente, actualizado_en, desde=None, hasta=None):
    meses = sorted(por_mes)
    desde = desde or next(iter(meses), None)
    hasta = hasta or next(iter(reversed(meses)), None)
    horas = sumar_horas_resumen(por_mes, [mes for mes in meses if desde <= mes <= hasta])
    requerido, realizado = horas['requerido'], horas['realizado']
    return {
        'year': year, 'meses': meses, 'desde': desde, 'hasta': hasta, 'corte': hasta,
        'requerido': round(requerido, 2), 'realizado': round(realizado, 2),
        'diferencia': round(realizado - requerido, 2),
        'cumplimiento': realizado / requerido if requerido else 0,
        'fuente': fuente, 'actualizado_en': actualizado_en.isoformat() if actualizado_en else None,
    }


@main_bp.route('/api/resumen-horas', methods=['GET'])
@login_requerido
def api_resumen_horas():
    """Resumen integral equivalente a la pestaña RESUMEN del libro operativo."""
    try:
        year = int(request.args.get('year') or anio_operativo())
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['El año no es válido']}), 400
    if not 2020 <= year <= 2100:
        return jsonify({'success': False, 'errores': ['El año debe estar entre 2020 y 2100']}), 400

    facturacion = facturacion_por_anio(Facturacion2026.query, year).all()
    horas_por_mes, fuente_horas, actualizado_horas = horas_resumen_por_mes(year)
    facturacion_operativa = [registro for registro in facturacion if not registro.es_next_gen]
    facturacion_next_gen = [registro for registro in facturacion if (registro.netx_gen or 0) != 0]
    dotacion_por_mes = dict(
        db.session.query(
            func.strftime('%Y-%m', DotacionClienteMensual.fecha),
            func.sum(DotacionClienteMensual.dotacion),
        ).filter(
            func.extract('year', DotacionClienteMensual.fecha) == year,
        ).group_by(func.strftime('%Y-%m', DotacionClienteMensual.fecha)).all()
    )
    def metricas(registros_grupo, dotacion=0):
        detalle = metricas_matriz(registros_grupo)
        tablero = resumen_dashboard(registros_grupo)
        total_facturado = tablero['total_facturado']
        total_objetivo = tablero['total_teorico']
        horas_objetivo = detalle['horas_objetivo']
        horas_facturadas = detalle['horas_facturadas']
        valor_hora_promedio = total_facturado / horas_facturadas if horas_facturadas else 0
        vh_objetivo_resumen = total_objetivo / horas_objetivo if horas_objetivo else 0
        alcance_facturacion = (
            (detalle['horas_real'] + detalle['variable_real'] + detalle['penalizaciones_bonos']) / total_objetivo * 100
            if total_objetivo else 0
        )
        total_desvio = tablero['desvio']
        return {
            **detalle,
            'dotacion_requerida': round(float(dotacion or 0), 2),
            'total_facturado': total_facturado,
            'total_real': tablero['total_real'],
            'total_obj': total_objetivo,
            'total_teorico': total_objetivo,
            'desvio': tablero['desvio'],
            'porcentaje_cumplimiento': round(alcance_facturacion, 2),
            'valor_hora_promedio': round(valor_hora_promedio, 2),
            'vh_objetivo_resumen': round(vh_objetivo_resumen, 2),
            'porcentaje_alcance_vh': round((valor_hora_promedio / vh_objetivo_resumen * 100) if vh_objetivo_resumen else 0, 2),
            'total_desvio': round(total_desvio, 2),
            'porcentaje_desvio': round((total_desvio / total_objetivo * 100) if total_objetivo else 0, 2),
            'participacion_desvio_horas': round((detalle['desvio_horas_monto'] / total_desvio * 100) if total_desvio else 0, 2),
            'participacion_desvio_variable': round((detalle['desvio_variable'] / total_desvio * 100) if total_desvio else 0, 2),
            'participacion_desvio_penalizaciones': round((detalle['penalizaciones_bonos'] / total_desvio * 100) if total_desvio else 0, 2),
            'participacion_desvio_total': 100 if total_desvio else 0,
        }

    filas = []
    for mes in range(1, 13):
        clave = f'{year}-{mes:02d}'
        registros_mes = [registro for registro in facturacion if registro.mes == clave]
        metricas_mes = aplicar_horas_resumen(
            metricas(registros_mes, dotacion_por_mes.get(clave)),
            horas_por_mes.get(clave, {}),
        )
        filas.append({'nombre': clave, **metricas_mes})
    dotaciones_con_dato = [fila['dotacion_requerida'] for fila in filas if fila['dotacion_requerida'] > 0]
    promedio_dotacion = sum(dotaciones_con_dato) / len(dotaciones_con_dato) if dotaciones_con_dato else 0

    def agrupar(clave):
        grupos = {}
        for registro in facturacion:
            nombre = clave(registro) or 'Sin asignar'
            grupos.setdefault(nombre, []).append(registro)
        return [{'nombre': nombre, **metricas(registros)} for nombre, registros in sorted(grupos.items(), key=lambda item: item[0].casefold())]

    trimestres = []
    for numero, meses in enumerate(((1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12)), 1):
        claves = {f'{year}-{mes:02d}' for mes in meses}
        registros = [registro for registro in facturacion if registro.mes in claves]
        dotaciones = [float(dotacion_por_mes.get(clave) or 0) for clave in claves if float(dotacion_por_mes.get(clave) or 0) > 0]
        metricas_trimestre = aplicar_horas_resumen(
            metricas(registros, sum(dotaciones) / len(dotaciones) if dotaciones else 0),
            sumar_horas_resumen(horas_por_mes, claves),
        )
        trimestres.append({'nombre': f'{numero}T', **metricas_trimestre})

    def familia(registro):
        texto = f'{registro.cliente or ""} {registro.campania or ""}'.casefold()
        if 'personal' in texto:
            return 'Personal'
        if 'santander' in texto or 'getnet' in texto:
            return 'Santander'
        return 'Multicampaña'

    total = aplicar_horas_resumen(metricas(facturacion, promedio_dotacion), sumar_horas_resumen(horas_por_mes))

    def participaciones(items):
        base = total['total_facturado']
        for item in items:
            item['participacion_operativa'] = round(item['total_facturado'] / base * 100, 2) if base else 0
        return items

    def agrupar_registros(registros_fuente, clave):
        grupos_salida = {}
        for registro in registros_fuente:
            nombre = clave(registro) or 'Sin asignar'
            grupos_salida.setdefault(nombre, []).append(registro)
        return [
            {'nombre': nombre, **metricas(registros)}
            for nombre, registros in sorted(grupos_salida.items(), key=lambda item: item[0].casefold())
        ]

    grupos = participaciones(agrupar_registros(facturacion_operativa, familia))
    gerencias = participaciones(agrupar_registros(facturacion_operativa, lambda registro: registro.gerente))
    detalle_jefaturas = []
    por_jefatura = {}
    for registro in facturacion_operativa:
        jefatura = registro.jefe_site or 'Sin asignar'
        clave_jefatura = normalizar_header(jefatura)
        grupo = por_jefatura.setdefault(clave_jefatura, {'nombre': jefatura, 'registros': []})
        grupo['registros'].append(registro)
    def detalle_jefatura(grupo):
        jefatura, registros = grupo['nombre'], grupo['registros']
        meses_jefatura = []
        for mes in range(1, 13):
            clave = f'{year}-{mes:02d}'
            meses_jefatura.append({'nombre': clave, **metricas([r for r in registros if r.mes == clave])})
        trimestres_jefatura = []
        for numero, meses in enumerate(((1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12)), 1):
            claves = {f'{year}-{mes:02d}' for mes in meses}
            trimestres_jefatura.append({'nombre': f'{numero}T', **metricas([r for r in registros if r.mes in claves])})
        return {
            'nombre': jefatura,
            'total': metricas(registros),
            'meses': meses_jefatura,
            'trimestres': trimestres_jefatura,
        }
    for grupo in sorted(por_jefatura.values(), key=lambda item: item['nombre'].casefold()):
        detalle_jefaturas.append(detalle_jefatura(grupo))
    seleccion_jefaturas = {normalizar_header(valor) for valor in request.args.getlist('jefatura') if valor}
    grupos_seleccionados = [grupo for clave, grupo in por_jefatura.items()
                           if not seleccion_jefaturas or clave in seleccion_jefaturas]
    detalle_seleccionado = detalle_jefatura({
        'nombre': ', '.join(grupo['nombre'] for grupo in grupos_seleccionados) if seleccion_jefaturas else 'Todas las jefaturas',
        'registros': [registro for grupo in grupos_seleccionados for registro in grupo['registros']],
    })
    jefaturas = participaciones([
        {'nombre': item['nombre'], **item['total']}
        for item in detalle_jefaturas
    ])
    next_gen = []
    for mes in range(1, 13):
        clave = f'{year}-{mes:02d}'
        registros_mes = [registro for registro in facturacion_next_gen if registro.mes == clave]
        next_gen.append({'nombre': clave, **metricas(registros_mes)})

    return jsonify({
        'success': True,
        'year': year,
        'filas': filas,
        'trimestres': trimestres,
        'grupos': grupos,
        'gerencias': gerencias,
        'jefaturas': jefaturas,
        'detalle_jefaturas': detalle_jefaturas,
        'detalle_seleccionado': detalle_seleccionado,
        'next_gen': next_gen,
        'total': total,
        'fuente_horas': fuente_horas,
        'reloj': medicion_reloj(year, horas_por_mes, fuente_horas, actualizado_horas),
    })


@main_bp.route('/api/dashboard/desvios', methods=['GET'])
@login_requerido
def api_dashboard_desvios():
    from .dashboard_desvios import construir_dashboard_desvios
    return jsonify(construir_dashboard_desvios(registros_filtrados(), request.args))


@main_bp.route('/api/kpis', methods=['GET'])
@login_requerido
def api_kpis():
    """Endpoint para obtener KPIs generales"""
    registros = registros_filtrados()
    
    if not registros:
        return jsonify({
            'success': True,
            'kpis': {
                'total_facturado': 0,
                'total_real': 0,
                'total_teorico': 0,
                'desvio': 0,
                'porcentaje_cumplimiento': 0,
                'porcentaje_cumplimiento_horas': 0,
                'porcentaje_cumplimiento_horas_adh': 0,
                'porcentaje_valor_hora': 0,
                'porcentaje_bono': 0,
                'porcentaje_cumplimiento_facturacion': 0,
                'horas_objetivo': 0,
                'horas_facturadas': 0,
                'bonos': 0,
                'variable_productivo': 0,
                'penalizaciones': 0,
                'tarifacion': 0
            }
        })

    kpis = resumen_dashboard(registros)
    
    return jsonify({
        'success': True,
        'kpis': kpis
    })


@main_bp.route('/api/grafico', methods=['GET'])
@login_requerido
def api_grafico():
    """Endpoint para datos del gráfico de evolución mensual"""
    filtros = filtros_request()

    query = db.session.query(
        Facturacion2026.mes,
        func.sum(Facturacion2026.horas_objetivo).label('horas_objetivo'),
        func.sum(Facturacion2026.horas_facturadas).label('horas_facturadas')
    )
    query = aplicar_filtros(query, **filtros)
    resultados = query.group_by(Facturacion2026.mes).order_by(Facturacion2026.mes).all()
    
    # Calcular totales reales y teóricos por mes
    datos = []
    for r in resultados:
        registros_mes = aplicar_filtros(
            Facturacion2026.query,
            mes=r.mes,
            cliente=filtros['cliente'],
            gerente=filtros['gerente'],
            jefe_site=filtros['jefe_site'],
            campania=filtros['campania'],
            subcampania=filtros['subcampania'],
            tipo_negocio=filtros['tipo_negocio']
        ).all()
        total_real = sum(reg.total_dashboard for reg in registros_mes)
        total_teorico = sum(reg.total_teorico for reg in registros_mes)
        
        datos.append({
            'mes': r.mes,
            'total_real': round(total_real, 2),
            'total_teorico': round(total_teorico, 2)
        })
    
    return jsonify({
        'success': True,
        'datos': datos
    })


@main_bp.route('/api/filtros', methods=['GET'])
@login_requerido
def api_filtros():
    """Opciones dinamicas disponibles para los filtros del dashboard."""
    filtros = filtros_request()
    return jsonify({
        'success': True,
        'filtros': {
            'years': opciones_filtro(filtros, 'year'),
            'meses': opciones_filtro(filtros, 'mes'),
            'clientes': opciones_filtro(filtros, 'cliente'),
            'gerentes': opciones_filtro(filtros, 'gerente'),
            'jefes_site': opciones_filtro(filtros, 'jefe_site'),
            'campanias': opciones_filtro(filtros, 'campania'),
            'subcampanias': opciones_filtro(filtros, 'subcampania'),
            'tipos_negocio': opciones_filtro(filtros, 'tipo_negocio'),
        }
    })


@main_bp.route('/api/por-cliente', methods=['GET'])
@login_requerido
def api_por_cliente():
    """Agrupacion ejecutiva por cliente."""
    registros = registros_filtrados()
    grupos = {}
    for registro in registros:
        cliente = (
            'Personal'
            if normalizar_header(registro.cliente).startswith('personal')
            else registro.cliente
        )
        grupos.setdefault(cliente, []).append(registro)

    datos = []
    for cliente, registros_cliente in grupos.items():
        resumen = resumen_dashboard(registros_cliente)
        gerentes = sorted({registro.gerente for registro in registros_cliente if registro.gerente})
        jefes_site = sorted({registro.jefe_site for registro in registros_cliente if registro.jefe_site})
        datos.append({
            'cliente': cliente,
            'gerente': gerentes[0] if len(gerentes) == 1 else ('Varios' if gerentes else None),
            'jefe_site': jefes_site[0] if len(jefes_site) == 1 else ('Varios' if jefes_site else None),
            'registros': len(registros_cliente),
            **resumen
        })

    # Si la selección existe en Datos Maestros pero aún no fue facturada, se
    # muestra con cero para que el filtro no parezca vacío.
    clientes_presentes = {normalizar_header(item['cliente']) for item in datos}
    for asignacion in asignaciones_maestras_filtradas(filtros_request()):
        cliente = (
            'Personal'
            if normalizar_header(asignacion.cliente).startswith('personal')
            else asignacion.cliente
        )
        clave_cliente = normalizar_header(cliente)
        if clave_cliente in clientes_presentes:
            continue
        datos.append({
            'cliente': cliente,
            'gerente': asignacion.gerente,
            'jefe_site': asignacion.jefe_site,
            'registros': 0,
            'horas_objetivo': 0, 'horas_facturadas': 0,
            'total_facturado': 0, 'total_real': 0, 'total_teorico': 0,
            'desvio': 0, 'porcentaje_cumplimiento': 0,
        })
        clientes_presentes.add(clave_cliente)

    datos.sort(key=lambda item: item['total_real'], reverse=True)
    return jsonify({'success': True, 'clientes': datos})


@main_bp.route('/api/comparativo', methods=['GET'])
@login_requerido
def api_comparativo():
    """Comparativo de horas objetivo contra horas facturadas."""
    filtros = filtros_comparativo_request()
    registros = aplicar_filtros(Facturacion2026.query, **filtros).order_by(
        Facturacion2026.mes,
        Facturacion2026.cliente
    ).all()

    resumen = resumen_registros(registros)
    resumen['diferencia_horas'] = round(resumen['horas_facturadas'] - resumen['horas_objetivo'], 2)
    resumen['cumplimiento_horas'] = round(
        (resumen['horas_facturadas'] / resumen['horas_objetivo'] * 100)
        if resumen['horas_objetivo'] > 0 else 0,
        2
    )

    grupos_mes = {}
    grupos_cliente = {}
    for registro in registros:
        grupos_mes.setdefault(registro.mes, []).append(registro)
        clave_cliente = (
            registro.cliente,
            registro.gerente,
            registro.jefe_site,
            registro.campania,
            registro.subcampania,
        )
        grupos_cliente.setdefault(clave_cliente, []).append(registro)

    por_mes = []
    for mes, registros_mes in grupos_mes.items():
        horas_objetivo = sum(r.horas_objetivo for r in registros_mes)
        horas_facturadas = sum(r.horas_facturadas for r in registros_mes)
        por_mes.append({
            'mes': mes,
            'horas_objetivo': round(horas_objetivo, 2),
            'horas_facturadas': round(horas_facturadas, 2),
            'diferencia_horas': round(horas_facturadas - horas_objetivo, 2),
            'cumplimiento_horas': round((horas_facturadas / horas_objetivo * 100) if horas_objetivo > 0 else 0, 2),
        })

    por_cliente = []
    for (cliente, gerente, jefe_site, campania, subcampania), registros_cliente in grupos_cliente.items():
        horas_objetivo = sum(r.horas_objetivo for r in registros_cliente)
        horas_facturadas = sum(r.horas_facturadas for r in registros_cliente)
        por_cliente.append({
            'cliente': cliente,
            'gerente': gerente,
            'jefe_site': jefe_site,
            'campania': campania,
            'subcampania': subcampania,
            'registros': len(registros_cliente),
            'horas_objetivo': round(horas_objetivo, 2),
            'horas_facturadas': round(horas_facturadas, 2),
            'diferencia_horas': round(horas_facturadas - horas_objetivo, 2),
            'cumplimiento_horas': round((horas_facturadas / horas_objetivo * 100) if horas_objetivo > 0 else 0, 2),
        })

    por_mes.sort(key=lambda item: item['mes'])
    por_cliente.sort(key=lambda item: abs(item['diferencia_horas']), reverse=True)

    return jsonify({
        'success': True,
        'kpis': resumen,
        'por_mes': por_mes,
        'por_cliente': por_cliente,
        'detalle': [r.to_dict() for r in registros],
    })


@main_bp.route('/api/matriz', methods=['GET'])
@login_requerido
def api_matriz():
    """Matriz mensual de cumplimiento por gerencia y apertura por jefe de site."""
    year = request.args.get('year', str(anio_operativo())).strip()
    try:
        year_number = int(year)
    except ValueError:
        year_number = 0
    if not 2020 <= year_number <= 2100:
        return jsonify({'success': False, 'errores': ['El anio debe estar entre 2020 y 2100.']}), 400
    year = str(year_number)
    filtros = filtros_request()
    meses = [f'{year}-{numero}' for numero, _ in MESES_MATRIZ]
    columnas = [{'key': mes, 'label': f'{label}-{year[-2:]}'} for mes, (_, label) in zip(meses, MESES_MATRIZ)]

    base_year = Facturacion2026.query.filter(Facturacion2026.mes.in_(meses))
    registros_year = aplicar_filtros(base_year, **filtros).all()
    registros_sin_filtros = aplicar_filtros(base_year).all()
    jefe_site = filtros.get('jefe_site')
    jefe_site_unico = jefe_site if isinstance(jefe_site, str) else ''

    asignaciones_segmento = defaultdict(list)
    for asignacion in AsignacionComercial.query.filter_by(activa=True).all():
        if not asignacion.segmento:
            continue
        cliente_clave = normalizar_header(asignacion.cliente)
        for servicio in (asignacion.campania, asignacion.subcampania):
            clave = (cliente_clave, normalizar_header(servicio))
            if asignacion not in asignaciones_segmento[clave]:
                asignaciones_segmento[clave].append(asignacion)

    def segmento_registro(registro):
        candidatas = asignaciones_segmento.get((
            normalizar_header(registro.cliente), normalizar_header(registro.campania),
        ), []) or asignaciones_segmento.get((
            normalizar_header(registro.cliente), normalizar_header(registro.subcampania),
        ), [])
        vigentes = [
            item for item in candidatas
            if (not item.vigencia_desde or item.vigencia_desde <= registro.mes)
            and (not item.vigencia_hasta or registro.mes <= item.vigencia_hasta)
        ]
        candidatas = vigentes or candidatas
        mismo_jefe = [
            item for item in candidatas
            if normalizar_header(item.jefe_site) == normalizar_header(registro.jefe_site)
        ]
        elegida = (mismo_jefe or candidatas or [None])[0]
        segmento = elegida.segmento if elegida else None
        if segmento:
            return segmento
        if normalizar_header(registro.cliente).startswith('personal'):
            return 'Sin segmento'
        return registro.tipo_negocio or 'Sin segmento'

    return jsonify({
        'success': True,
        'year': year,
        'columnas': [{'key': 'total', 'label': year}, *columnas],
        'filtros': {
            'clientes': opciones_filtro({**filtros, 'mes': meses}, 'cliente'),
            'gerentes': opciones_filtro({**filtros, 'mes': meses}, 'gerente'),
            'jefes_site': opciones_filtro({**filtros, 'mes': meses}, 'jefe_site'),
            'campanias': opciones_filtro({**filtros, 'mes': meses}, 'campania'),
            'subcampanias': opciones_filtro({**filtros, 'mes': meses}, 'subcampania'),
            'tipos_negocio': opciones_filtro({**filtros, 'mes': meses}, 'tipo_negocio'),
        },
        'jefes_site': sorted({r.jefe_site for r in registros_sin_filtros if r.jefe_site}),
        'tipos_negocio': sorted({r.tipo_negocio for r in registros_sin_filtros if r.tipo_negocio}),
        'seleccion': filtros,
        'tipo_negocio': filtros.get('tipo_negocio') or '',
        'total_gerencia': matriz_grupos(registros_year, 'gerente', meses),
        'total': metricas_matriz(registros_year),
        'resumen_segmento': matriz_grupos([
            registro for registro in registros_year
            if normalizar_header(registro.cliente).startswith('personal')
            and normalizar_header(segmento_registro(registro)) not in ('', 'sin segmento')
        ], segmento_registro, meses),
        'resumen_jefatura': matriz_grupos(registros_year, 'jefe_site', meses),
        'apertura_jefe_site': matriz_servicios_por_jefatura(registros_year, meses),
        'jefe_site': jefe_site_unico,
    })


def payload_proyeccion(data):
    cliente = str(data.get('cliente') or '').strip()
    campania = nombre_campania_canonico(data.get('campania'))
    mes = str(data.get('mes') or '').strip()
    errores = []
    tipo_plp = str(data.get('tipo_plp') or '').strip()
    horas_carga_manual = bool(tipo_plp)
    if tipo_plp:
        cliente = 'Personal'
        campania = str(data.get('campania_plp') or campania).strip()
    horas_requeridas_manual = 0
    carga_semanal_plp = normalizar_carga_semanal(data.get('carga_semanal_plp') or 'L a V')
    try:
        carga_horaria_plp = parse_numero(data.get('carga_horaria_plp') if data.get('carga_horaria_plp') not in (None, '') else 6)
    except ValueError:
        carga_horaria_plp = 0
        errores.append('La jornada laboral PLP no es válida')
    if tipo_plp:
        if tipo_plp not in SERVICIOS_PERSONAL:
            errores.append('El tipo PLP no es válido')
        try:
            horas_requeridas_manual = parse_numero(data.get('horas_requeridas_manual'))
        except ValueError:
            errores.append('Las horas PLP no son válidas')
        if horas_requeridas_manual < 0:
            errores.append('Las horas PLP no pueden ser negativas')
        if carga_horaria_plp <= 0:
            errores.append('La jornada laboral PLP debe ser mayor a cero')

    try:
        year = int(data.get('year') or (mes.split('-')[0] if '-' in mes else anio_operativo()))
    except (TypeError, ValueError):
        year = anio_operativo()
        errores.append('El año no es valido')

    if not cliente:
        errores.append('El cliente es obligatorio')
    if not campania:
        errores.append('La campaña es obligatoria')
    if not mes_valido(mes):
        errores.append('El mes no es valido')
    else:
        mes = mes_valido(mes)
        year = int(mes[:4])

    try:
        porcentaje_cumplimiento = parse_numero(data.get('porcentaje_cumplimiento') if data.get('porcentaje_cumplimiento') not in (None, '') else 100)
    except ValueError:
        porcentaje_cumplimiento = 0
        errores.append('Hay valores numericos con formato invalido')

    dias_objetivo_manual = None
    horas_requeridas_override = None
    if not tipo_plp:
        try:
            if data.get('dias_objetivo_manual') not in (None, ''):
                dias_objetivo_manual = int(parse_numero(data.get('dias_objetivo_manual')))
            if data.get('horas_requeridas_override') not in (None, ''):
                horas_requeridas_override = parse_numero(data.get('horas_requeridas_override'))
        except (TypeError, ValueError):
            errores.append('Los días u horas manuales no tienen un formato válido')
        if dias_objetivo_manual is not None and dias_objetivo_manual <= 0:
            errores.append('Los días hábiles manuales deben ser mayores a cero')
        if horas_requeridas_override is not None and horas_requeridas_override < 0:
            errores.append('Las horas requeridas manuales no pueden ser negativas')

    es_personal = 'personal' in normalizar_header(f'{cliente} {campania}')
    tiene_nocturnidad = bool(data.get('tiene_nocturnidad')) and es_personal
    try:
        porcentaje_nocturnidad = parse_numero(data.get('porcentaje_nocturnidad') or 0)
    except ValueError:
        porcentaje_nocturnidad = 0
        errores.append('El porcentaje de nocturnidad no es valido')
    if tiene_nocturnidad and not (0 < porcentaje_nocturnidad < 100):
        errores.append('El porcentaje de nocturnidad debe ser mayor a 0 y menor a 100')
    if not tiene_nocturnidad:
        porcentaje_nocturnidad = 0

    jornadas = []
    raw_jornadas = data.get('jornadas') if isinstance(data.get('jornadas'), list) else []
    if not raw_jornadas:
        raw_jornadas = [{
            'dotacion_requerida': data.get('dotacion_requerida'),
            'carga_semanal': data.get('carga_semanal'),
            'carga_horaria': data.get('carga_horaria'),
        }]

    for index, item in enumerate(raw_jornadas, start=1):
        try:
            dotacion = parse_numero(item.get('dotacion_requerida'))
            carga_horaria = parse_numero(item.get('carga_horaria'))
        except (AttributeError, ValueError):
            errores.append(f'La jornada {index} tiene valores numericos invalidos')
            continue
        carga_semanal = normalizar_carga_semanal(item.get('carga_semanal'))
        if dotacion < 0:
            errores.append(f'La dotacion de la jornada {index} no puede ser negativa')
        if carga_horaria < 0:
            errores.append(f'La carga horaria de la jornada {index} no puede ser negativa')
        if dotacion > 0 or carga_horaria > 0:
            jornadas.append({
                'dotacion_requerida': dotacion,
                'carga_semanal': carga_semanal,
                'carga_horaria': carga_horaria,
            })

    if not jornadas and not horas_carga_manual:
        errores.append('Debe cargar al menos una jornada con dotacion y carga horaria')
    if porcentaje_cumplimiento < 0:
        errores.append('El porcentaje de cumplimiento no puede ser negativo')

    return {
        'errores': errores,
        'valores': {
            'cliente': cliente,
            'campania': campania,
            'year': year,
            'mes': mes,
            'jornadas': jornadas,
            'porcentaje_cumplimiento': porcentaje_cumplimiento,
            'tiene_nocturnidad': tiene_nocturnidad,
            'porcentaje_nocturnidad': porcentaje_nocturnidad,
            'tipo_plp': tipo_plp,
            'horas_carga_manual': horas_carga_manual,
            'horas_requeridas_manual': horas_requeridas_manual,
            'carga_semanal_plp': carga_semanal_plp,
            'carga_horaria_plp': carga_horaria_plp,
            'dias_objetivo_manual': dias_objetivo_manual,
            'horas_requeridas_override': horas_requeridas_override,
        }
    }


def payload_precio(data):
    cliente = str(data.get('cliente') or '').strip()
    campania = nombre_campania_canonico(data.get('campania'))
    mes = str(data.get('mes') or '').strip()
    errores = []

    try:
        year = int(data.get('year') or (mes.split('-')[0] if '-' in mes else anio_operativo()))
    except (TypeError, ValueError):
        year = anio_operativo()
        errores.append('El año no es valido')

    if not cliente:
        errores.append('El cliente es obligatorio')
    if not campania:
        errores.append('La campaña es obligatoria')
    if not mes_valido(mes):
        errores.append('El mes no es valido')
    else:
        mes = mes_valido(mes)
        year = int(mes[:4])

    try:
        precio_base = parse_numero(data.get('precio_base'))
        alcance_porcentaje = parse_numero(data.get('alcance_porcentaje') if data.get('alcance_porcentaje') not in (None, '') else 100)
        importe_fijo_mensual = parse_numero(data.get('importe_fijo_mensual') if data.get('importe_fijo_mensual') not in (None, '') else 0)
    except ValueError:
        precio_base = 0
        alcance_porcentaje = 0
        importe_fijo_mensual = 0
        errores.append('Hay valores numericos con formato invalido')

    if precio_base < 0:
        errores.append('El precio no puede ser negativo')
    if alcance_porcentaje < 0:
        errores.append('El alcance no puede ser negativo')
    if importe_fijo_mensual < 0:
        errores.append('El pago mensual fijo no puede ser negativo')

    return {
        'errores': errores,
        'valores': {
            'site': str(data.get('site') or '').strip(),
            'cliente': cliente,
            'campania': campania,
            'year': year,
            'mes': mes,
            'precio_base': precio_base,
            'alcance_porcentaje': alcance_porcentaje,
            'importe_fijo_mensual': importe_fijo_mensual,
        }
    }


def headers_template_precios(year):
    meses = [
        f'{label}-{str(year)[-2:]}'
        for _, label in MESES_PROYECCION
    ]
    fijos = [
        f'Fijo {label}-{str(year)[-2:]}'
        for _, label in MESES_PROYECCION
    ]
    return ['Cuenta', 'Site', 'Cliente'] + meses + fijos


def header_mes_precio(header):
    texto = normalizar_header(header)
    if texto.startswith('fijo '):
        return None
    partes = texto.split('-')
    if len(partes) != 2:
        return None
    labels = {label: numero for numero, label in MESES_PROYECCION}
    mes_numero = labels.get(partes[0])
    if not mes_numero:
        return None
    try:
        year = int(partes[1])
    except ValueError:
        return None
    year += 2000 if year < 100 else 0
    return f'{year}-{mes_numero}'


def header_mes_fijo_precio(header):
    texto = normalizar_header(header)
    if not texto.startswith('fijo '):
        return None
    return header_mes_precio(texto.replace('fijo ', '', 1))


def resolver_cliente_campania_precio(site, nombre, cuenta=''):
    site_normalizado = normalizar_header(site)
    nombre = nombre_campania_canonico(nombre)
    nombre_normalizado = normalizar_header(nombre)
    cuenta_normalizada = normalizar_header(cuenta)
    asignacion = None
    asignaciones = AsignacionComercial.query.filter_by(activa=True).all()
    if cuenta_normalizada:
        asignacion = next((candidata for candidata in asignaciones
                           if normalizar_header(candidata.cliente) == cuenta_normalizada
                           and normalizar_header(candidata.campania) == nombre_normalizado), None)
    if not asignacion:
        for candidata in asignaciones:
            if site_normalizado and normalizar_header(candidata.gerente) != site_normalizado:
                continue
            if normalizar_header(candidata.campania) == nombre_normalizado or normalizar_header(candidata.cliente) == nombre_normalizado:
                asignacion = candidata
                break
    if asignacion:
        return asignacion.cliente, asignacion.campania
    return (str(cuenta or nombre).strip(), nombre)


def sites_por_clave_precio(cliente, campania):
    asignacion = AsignacionComercial.query.filter_by(
        activa=True,
        cliente=cliente,
        campania=campania,
    ).first()
    if asignacion:
        return asignacion.gerente or asignacion.jefe_site or ''
    return ''


TIPOS_FERIADO = ('Inamovible', 'Trasladable', 'Puente', 'Manual')


def payload_feriado(data):
    errores = []
    nombre = str(data.get('nombre') or '').strip()
    tipo = str(data.get('tipo') or 'Manual').strip()
    activo = bool(data.get('activo', True))
    fecha_raw = str(data.get('fecha') or '').strip()

    if not nombre:
        errores.append('El nombre del feriado es obligatorio')
    if tipo not in TIPOS_FERIADO:
        errores.append('El tipo de feriado no es valido')
    try:
        fecha = datetime.strptime(fecha_raw, '%Y-%m-%d').date()
    except ValueError:
        fecha = None
        errores.append('La fecha del feriado no es valida')

    return {
        'errores': errores,
        'valores': {
            'nombre': nombre,
            'tipo': tipo,
            'activo': activo,
            'fecha': fecha,
            'year': fecha.year if fecha else None,
        }
    }


@main_bp.route('/api/calendario-operativo', methods=['GET'])
@login_requerido
def api_calendario_operativo():
    year = int(request.args.get('year') or anio_operativo())
    feriados = FeriadoOperativo.query.filter_by(year=year).order_by(FeriadoOperativo.fecha).all()
    return jsonify({
        'success': True,
        'year': year,
        'tipos': list(TIPOS_FERIADO),
        'feriados': [feriado.to_dict() for feriado in feriados],
    })


@main_bp.route('/api/calendario-operativo', methods=['POST'])
@edicion_requerida
def api_guardar_feriado():
    data = request.get_json(silent=True) or {}
    normalizado = payload_feriado(data)
    if normalizado['errores']:
        return jsonify({'success': False, 'errores': normalizado['errores']}), 400
    valores = normalizado['valores']
    feriado_id = data.get('id')

    if feriado_id:
        feriado = FeriadoOperativo.query.get_or_404(feriado_id)
        fecha_anterior = feriado.fecha
        duplicado = FeriadoOperativo.query.filter_by(fecha=valores['fecha']).filter(FeriadoOperativo.id != feriado.id).first()
        if duplicado:
            return jsonify({'success': False, 'errores': ['Ya existe un feriado cargado para esa fecha']}), 400
    else:
        feriado = FeriadoOperativo.query.filter_by(fecha=valores['fecha']).first()
        fecha_anterior = None
        if not feriado:
            feriado = FeriadoOperativo()
            db.session.add(feriado)

    for campo, valor in valores.items():
        setattr(feriado, campo, valor)
    db.session.flush()
    recalculadas = recalcular_proyecciones_mes(feriado.year, feriado.fecha.month)
    if fecha_anterior and fecha_anterior != feriado.fecha:
        recalculadas += recalcular_proyecciones_mes(fecha_anterior.year, fecha_anterior.month)
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'Feriado guardado. {recalculadas} proyeccion(es) recalculada(s).',
        'feriado': feriado.to_dict(),
    })


@main_bp.route('/api/calendario-operativo/<int:feriado_id>', methods=['DELETE'])
@eliminacion_requerida
def api_eliminar_feriado(feriado_id):
    feriado = FeriadoOperativo.query.get_or_404(feriado_id)
    year = feriado.year
    mes_numero = feriado.fecha.month
    db.session.delete(feriado)
    db.session.flush()
    recalculadas = recalcular_proyecciones_mes(year, mes_numero)
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'Feriado eliminado. {recalculadas} proyeccion(es) recalculada(s).',
    })


@main_bp.route('/api/matriz-precios', methods=['GET'])
@login_requerido
def api_matriz_precios():
    year = int(request.args.get('year') or anio_operativo())
    meses = [item['value'] for item in opciones_meses_proyeccion(year)]
    registros = ProyeccionPrecio.query.filter(ProyeccionPrecio.mes.in_(meses)).order_by(
        ProyeccionPrecio.cliente,
        ProyeccionPrecio.campania,
        ProyeccionPrecio.mes,
    ).all()
    pares = filas_maestras_proyeccion()
    sites_por_clave = {
        (normalizar_header(item['cliente']), normalizar_header(item['campania'])): item['site']
        for item in pares
    }
    return jsonify({
        'success': True,
        'year': year,
        'meses': opciones_meses_proyeccion(year),
        'asociaciones': pares,
        'precios': [
            {
                **registro.to_dict(),
                'site': normalizar_site(registro.site or sites_por_clave.get(
                    (normalizar_header(registro.cliente), normalizar_header(registro.campania)), ''
                )),
                'mes_label': etiqueta_mes_proyeccion(registro.mes),
            }
            for registro in registros
        ],
    })


@main_bp.route('/api/matriz-precios', methods=['POST'])
@edicion_requerida
def api_guardar_matriz_precio():
    data = request.get_json(silent=True) or {}
    normalizado = payload_precio(data)
    if normalizado['errores']:
        return jsonify({'success': False, 'errores': normalizado['errores']}), 400
    valores = normalizado['valores']
    precio_id = data.get('id')
    if precio_id:
        precio = ProyeccionPrecio.query.get_or_404(precio_id)
        if (
            precio.cliente != valores['cliente']
            or precio.campania != valores['campania']
            or precio.mes != valores['mes']
        ):
            return jsonify({'success': False, 'errores': ['La edición replica ajustes sobre la misma campaña y mes. Para cambiar cliente, campaña o mes, cree un precio nuevo.']}), 400

    guardados = []
    antes = []
    site_asignado = valores.get('site') or sites_por_clave_precio(valores['cliente'], valores['campania']) or ''
    meses_a_guardar = [valores['mes']] if valores.get('horas_carga_manual') else meses_proyeccion_desde(valores['mes'])
    for mes in meses_a_guardar:
        precio = ProyeccionPrecio.query.filter_by(
            cliente=valores['cliente'],
            campania=valores['campania'],
            mes=mes,
        ).first()
        antes.append(precio.to_dict() if precio else None)
        if not precio:
            precio = ProyeccionPrecio()
            db.session.add(precio)
        precio.site = site_asignado or precio.site or ''
        precio.cliente = valores['cliente']
        precio.campania = valores['campania']
        precio.year = int(mes[:4])
        precio.mes = mes
        precio.precio_base = valores['precio_base']
        precio.alcance_porcentaje = valores['alcance_porcentaje']
        precio.importe_fijo_mensual = valores['importe_fijo_mensual']
        precio.recalcular()
        guardados.append(precio)

    db.session.flush()
    despues = [precio.to_dict() for precio in guardados]
    registrar_historial(
        'edicion' if any(antes) else 'creacion',
        'matriz_precios',
        valores['mes'],
        f'Precios guardados: {valores["cliente"]} / {valores["campania"]} desde {valores["mes"]}',
        antes={'precios': antes},
        despues={'precios': despues},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'{len(guardados)} precio(s) guardado(s)',
        'precios': [
            {**precio.to_dict(), 'mes_label': etiqueta_mes_proyeccion(precio.mes)}
            for precio in guardados
        ],
    })


@main_bp.route('/api/matriz-precios/inflacion', methods=['POST'])
@edicion_requerida
def api_aplicar_inflacion_matriz_precios():
    data = request.get_json(silent=True) or {}
    mes = mes_valido(str(data.get('mes') or '').strip())
    errores = []
    if not mes:
        errores.append('El mes no es valido')

    try:
        indice_inflacion = parse_numero(data.get('indice_inflacion') if data.get('indice_inflacion') not in (None, '') else 0)
    except ValueError:
        indice_inflacion = 0
        errores.append('El indice de inflacion tiene un formato invalido')

    if indice_inflacion < -100:
        errores.append('El indice de inflacion no puede ser menor a -100%')

    if errores:
        return jsonify({'success': False, 'errores': errores}), 400

    meses_afectados = meses_proyeccion_desde(mes)
    precios = ProyeccionPrecio.query.filter(ProyeccionPrecio.mes.in_(meses_afectados)).order_by(
        ProyeccionPrecio.cliente,
        ProyeccionPrecio.campania,
        ProyeccionPrecio.mes,
    ).all()
    antes = [precio.to_dict() for precio in precios]
    factor_inflacion = 1 + (indice_inflacion / 100)

    for precio in precios:
        precio.precio_base = redondear_moneda(redondear_moneda(precio.precio_base) * factor_inflacion)
        precio.recalcular()

    db.session.flush()
    despues = [precio.to_dict() for precio in precios]
    registrar_historial(
        'edicion',
        'matriz_precios',
        mes,
        f'Inflacion aplicada: {indice_inflacion}% desde {mes}',
        antes={'precios': antes, 'indice_inflacion': indice_inflacion},
        despues={'precios': despues, 'indice_inflacion': indice_inflacion},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'Inflacion aplicada a {len(precios)} precio(s)',
        'precios': [
            {**precio.to_dict(), 'mes_label': etiqueta_mes_proyeccion(precio.mes)}
            for precio in precios
        ],
    })


@main_bp.route('/api/matriz-precios/<int:precio_id>', methods=['DELETE'])
@eliminacion_requerida
def api_eliminar_matriz_precio(precio_id):
    precio = ProyeccionPrecio.query.get_or_404(precio_id)
    antes = precio.to_dict()
    db.session.delete(precio)
    registrar_historial(
        'eliminacion',
        'matriz_precios',
        precio_id,
        f'Precio eliminado: {antes.get("cliente")} / {antes.get("campania")} / {antes.get("mes")}',
        antes={'precios': [antes]},
        despues={'precios': []},
    )
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Precio eliminado'})


@main_bp.route('/api/matriz-precios/template', methods=['GET'])
@login_requerido
def api_template_matriz_precios():
    year = int(request.args.get('year') or anio_operativo())
    meses = [item['value'] for item in opciones_meses_proyeccion(year)]
    registros = ProyeccionPrecio.query.filter(ProyeccionPrecio.mes.in_(meses)).all()
    asociaciones = filas_maestras_proyeccion()

    mapa_precios = {
        (normalizar_header(registro.cliente), normalizar_header(registro.campania), registro.mes): registro.precio_final or 0
        for registro in registros
    }
    mapa_fijos = {
        (normalizar_header(registro.cliente), normalizar_header(registro.campania), registro.mes): registro.importe_fijo_mensual or ''
        for registro in registros
        if registro.importe_fijo_mensual
    }
    sites_precios = {
        (normalizar_header(registro.cliente), normalizar_header(registro.campania)): registro.site or ''
        for registro in registros
        if registro.site
    }
    filas = []
    vistos = set()
    for asignacion in asociaciones:
        clave = (normalizar_header(asignacion['cliente']), normalizar_header(asignacion['campania']))
        if clave in vistos:
            continue
        vistos.add(clave)
        filas.append([
            asignacion['cliente'],
            normalizar_site(sites_precios.get(clave) or asignacion['site']),
            asignacion['campania'],
            *[
                mapa_precios.get((*clave, mes), '')
                for mes in meses
            ],
            *[
                mapa_fijos.get((*clave, mes), '')
                for mes in meses
            ],
        ])

    for registro in registros:
        clave = (normalizar_header(registro.cliente), normalizar_header(registro.campania))
        if clave in vistos:
            continue
        vistos.add(clave)
        filas.append([
            registro.cliente,
            sites_precios.get(clave, ''),
            registro.campania or registro.cliente,
            *[
                mapa_precios.get((*clave, mes), '')
                for mes in meses
            ],
            *[
                mapa_fijos.get((*clave, mes), '')
                for mes in meses
            ],
        ])

    if not filas:
        filas.append(['Ej: Assurant', 'Ej: Gerencia Multicampaña', 'Ej: Assurant', 13662.53, 13662.53, 13662.53, '', '', '', '', '', '', '', '', '', 250000, 250000, 250000, '', '', '', '', '', '', '', '', ''])

    contenido = crear_xlsx(headers_template_precios(year), filas)
    return Response(
        contenido,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename="plantilla_precios_{year}.xlsx"'}
    )


@main_bp.route('/api/matriz-precios/importar', methods=['POST'])
@carga_requerida
def api_importar_matriz_precios():
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename:
        return jsonify({'success': False, 'errores': ['Seleccione un archivo para importar']}), 400

    nombre = archivo.filename.lower()
    contenido_bytes = archivo.read()
    try:
        if nombre.endswith('.xlsx'):
            filas = filas_desde_xlsx(contenido_bytes)
        elif nombre.endswith('.csv'):
            filas = filas_desde_csv(decodificar_texto_importacion(contenido_bytes))
        else:
            return jsonify({'success': False, 'errores': ['Use un archivo .xlsx o .csv con el template de precios']}), 400
    except Exception:
        return jsonify({'success': False, 'errores': ['No pude leer el archivo. Descargue nuevamente el template y vuelva a completarlo.']}), 400

    if len(filas) < 2:
        return jsonify({'success': False, 'errores': ['No se encontraron filas para importar']}), 400

    headers = [normalizar_header(celda) for celda in filas[0]]
    mapa = {header: index for index, header in enumerate(headers)}
    cuenta_index = mapa.get('cuenta')
    site_index = mapa.get('site')
    cliente_index = mapa.get('cliente')
    if site_index is None or cliente_index is None:
        return jsonify({'success': False, 'errores': ['El template debe tener las columnas Site y Cliente']}), 400

    columnas_mes = []
    columnas_fijo = []
    for index, header_original in enumerate(filas[0]):
        mes = header_mes_precio(header_original)
        if mes:
            columnas_mes.append((index, mes))
        mes_fijo = header_mes_fijo_precio(header_original)
        if mes_fijo:
            columnas_fijo.append((index, mes_fijo))
    if not columnas_mes:
        return jsonify({'success': False, 'errores': ['No encontre columnas de meses con formato ene-26, feb-26, etc.']}), 400

    errores = []
    guardados = []
    antes = []
    for numero_fila, fila in enumerate(filas[1:], start=2):
        if not any(str(celda or '').strip() for celda in fila):
            continue
        cuenta = str(fila[cuenta_index] if cuenta_index is not None and cuenta_index < len(fila) else '').strip()
        site = str(fila[site_index] if site_index < len(fila) else '').strip()
        nombre_cliente = str(fila[cliente_index] if cliente_index < len(fila) else '').strip()
        if normalizar_header(site).startswith('ej:') or normalizar_header(nombre_cliente).startswith('ej:'):
            continue
        if not nombre_cliente:
            errores.append(f'Fila {numero_fila}: Cliente es obligatorio')
            continue
        cliente, campania = resolver_cliente_campania_precio(site, nombre_cliente, cuenta)
        meses_a_importar = sorted({mes for _, mes in columnas_mes} | {mes for _, mes in columnas_fijo})
        for mes in meses_a_importar:
            precio_columna = next((index for index, mes_columna in columnas_mes if mes_columna == mes), None)
            fijo_columna = next((index for index, mes_columna in columnas_fijo if mes_columna == mes), None)
            fijo_presente = fijo_columna is not None
            valor = fila[precio_columna] if precio_columna is not None and precio_columna < len(fila) else ''
            valor_fijo = fila[fijo_columna] if fijo_columna is not None and fijo_columna < len(fila) else ''
            precio_con_valor = valor not in (None, '') and str(valor).strip() != ''
            fijo_con_valor = fijo_presente and valor_fijo not in (None, '') and str(valor_fijo).strip() != ''
            if (
                not precio_con_valor
                and not fijo_con_valor
            ):
                continue
            try:
                precio_base = parse_numero(valor) if precio_con_valor else 0
                importe_fijo_mensual = parse_numero(valor_fijo) if fijo_con_valor else 0
            except ValueError:
                errores.append(f'Fila {numero_fila}, {mes}: precio o fijo invalido')
                continue
            registro = ProyeccionPrecio.query.filter_by(
                cliente=cliente,
                campania=campania,
                mes=mes,
            ).first()
            antes.append(registro.to_dict() if registro else None)
            if not registro:
                registro = ProyeccionPrecio()
                db.session.add(registro)
            registro.site = site
            registro.cliente = cliente
            registro.campania = campania
            registro.year = int(mes[:4])
            registro.mes = mes
            if precio_con_valor:
                registro.precio_base = precio_base
            elif not registro.id:
                registro.precio_base = 0
            if precio_con_valor or not registro.id:
                registro.alcance_porcentaje = 100
            if fijo_con_valor:
                registro.importe_fijo_mensual = importe_fijo_mensual
            elif not registro.id:
                registro.importe_fijo_mensual = 0
            registro.recalcular()
            guardados.append(registro)

    if errores:
        return jsonify({'success': False, 'errores': errores[:30]}), 400
    if not guardados:
        return jsonify({'success': False, 'errores': ['No hay precios validos para importar']}), 400

    db.session.flush()
    despues = [registro.to_dict() for registro in guardados]
    registrar_historial(
        'edicion' if any(antes) else 'creacion',
        'matriz_precios',
        ','.join(sorted({str(registro.year) for registro in guardados})),
        f'Importacion de precios: {len(guardados)} registro(s)',
        antes={'precios': antes},
        despues={'precios': despues},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'{len(guardados)} precio(s) importado(s)',
        'years': sorted({registro.year for registro in guardados}),
    })


def construir_resumen_proyeccion_data(year):
    meses_info = opciones_meses_proyeccion(year)
    meses = [item['value'] for item in meses_info]

    asociaciones = AsignacionComercial.query.filter_by(activa=True).all()
    sites_regularizados = {
        (normalizar_header(registro.cliente), normalizar_nombre_variable(registro.campania)): registro
        for registro in SiteProyeccion.query.all()
    }

    def regularizacion(cliente, campania):
        clave_campania = normalizar_nombre_variable(campania)
        if clave_campania.endswith(' nocturnidad'):
            clave_campania = clave_campania[:-len(' nocturnidad')]
        return sites_regularizados.get((normalizar_header(cliente), clave_campania))

    def site_regularizado(cliente, campania):
        registro = regularizacion(cliente, campania)
        return registro.site if registro else None
    sites_por_clave = {}
    sites_por_nombre = {}
    for asignacion in asociaciones:
        site_asignado = normalizar_site(asignacion.gerente or asignacion.jefe_site or 'Sin site')
        sites_por_clave.setdefault((asignacion.cliente, asignacion.campania), site_asignado)
        sites_por_nombre.setdefault(normalizar_header(asignacion.campania), site_asignado)
        sites_por_nombre.setdefault(normalizar_header(asignacion.cliente), site_asignado)

    # Personal se valoriza desde sus aperturas PLP, que distinguen servicio y
    # nocturnidad. La fila regular de la Matriz es el agregado de esas mismas
    # horas: conservar ambos circuitos duplica Facturación horas y Variable.
    proyecciones = ProyeccionMatriz.query.filter(
        ProyeccionMatriz.mes.in_(meses),
        db.or_(
            db.and_(ProyeccionMatriz.tipo_plp.isnot(None), ProyeccionMatriz.tipo_plp != ''),
            func.lower(func.trim(ProyeccionMatriz.cliente)) != 'personal',
        ),
    ).all()
    precios = ProyeccionPrecio.query.filter(ProyeccionPrecio.mes.in_(meses)).all()
    precios_por_clave = {}
    precios_por_nombre = {}
    precios_por_nombre_variable = {}
    for precio in precios:
        site_precio = (
            (precio.site or '').strip()
            or sites_por_clave.get((precio.cliente, precio.campania))
            or sites_por_nombre.get(normalizar_header(precio.campania))
            or sites_por_nombre.get(normalizar_header(precio.cliente))
        )
        precios_por_clave[(precio.cliente, precio.campania, precio.mes)] = precio
        precios_por_nombre.setdefault((normalizar_header(precio.campania), precio.mes), precio)
        precios_por_nombre.setdefault((normalizar_header(precio.cliente), precio.mes), precio)
        precios_por_nombre_variable.setdefault((normalizar_nombre_variable(precio.campania), precio.mes), precio)
        precios_por_nombre_variable.setdefault((normalizar_nombre_variable(precio.cliente), precio.mes), precio)

    filas = []
    total_general = {mes: 0 for mes in meses}
    totales_por_site = {}

    def registrar_orden_alta(fila, registro):
        creado = getattr(registro, 'creado_en', None)
        if creado:
            orden = creado.isoformat()
            fila['orden_alta'] = min(fila.get('orden_alta', orden), orden)

    for proyeccion in proyecciones:
        clave = (proyeccion.cliente, proyeccion.campania)
        precio = (
            precios_por_clave.get((proyeccion.cliente, proyeccion.campania, proyeccion.mes))
            or precios_por_nombre.get((normalizar_header(proyeccion.campania), proyeccion.mes))
            or precios_por_nombre.get((normalizar_header(proyeccion.cliente), proyeccion.mes))
        )
        if not precio:
            continue
        site = 'Personal' if proyeccion.tipo_plp else (
            (precio.site or '').strip()
            or sites_por_clave.get(clave)
            or sites_por_nombre.get(normalizar_header(proyeccion.campania))
            or sites_por_nombre.get(normalizar_header(proyeccion.cliente))
            or site_original_next_gen(proyeccion.cliente, proyeccion.campania)
        )
        site = normalizar_site(site)
        if normalizar_header(site) == 'next gen':
            site = site_original_next_gen(proyeccion.cliente, proyeccion.campania)
        for nombre_campania, horas, _ in aperturas_nocturnidad(proyeccion):
            site_apertura = normalizar_site(site_regularizado(proyeccion.cliente, nombre_campania) or site)
            precio_apertura = (
                precios_por_clave.get((proyeccion.cliente, nombre_campania, proyeccion.mes))
                or precios_por_nombre_variable.get(
                    (normalizar_nombre_variable(nombre_campania), proyeccion.mes)
                )
                or precio
            )
            valor = horas * (precio_apertura.precio_final or 0)
            fila_clave = (site_apertura, proyeccion.cliente, nombre_campania, 'Horas')
            fila = next((item for item in filas if item['clave'] == fila_clave), None)
            if not fila:
                fila = {
                    'clave': fila_clave,
                    'site': site_apertura,
                    'cliente': proyeccion.cliente,
                    'campania': nombre_campania,
                    'campania_facturacion': nombre_campania,
                    'concepto': 'Horas',
                    'meses': {mes: 0 for mes in meses},
                    'total': 0,
                }
                filas.append(fila)
            registrar_orden_alta(fila, proyeccion)
            fila['meses'][proyeccion.mes] += valor
            fila['total'] += valor
            total_general[proyeccion.mes] += valor
            totales_por_site.setdefault(site_apertura, {mes: 0 for mes in meses})
            totales_por_site[site_apertura][proyeccion.mes] += valor

    # Si una apertura no tiene proyección propia en un mes, usa la proyección
    # base de su cliente. La relación apertura→cliente se aprende de los otros
    # meses cargados (caso Unicef Activos+Leads en enero).
    cliente_por_apertura = {
        normalizar_nombre_variable(item.campania): item.cliente
        for item in proyecciones
        if normalizar_nombre_variable(item.campania) != normalizar_nombre_variable(item.cliente)
        and not item.tipo_plp
    }
    proyecciones_exactas = {
        (normalizar_nombre_variable(item.campania), item.mes) for item in proyecciones
    }
    proyeccion_base = {
        (normalizar_header(item.cliente), item.mes): item
        for item in proyecciones
        if normalizar_nombre_variable(item.campania) == normalizar_nombre_variable(item.cliente)
        and not item.tipo_plp
    }
    for precio in precios:
        clave_apertura = normalizar_nombre_variable(precio.campania)
        cliente_padre = cliente_por_apertura.get(clave_apertura)
        if not cliente_padre or (clave_apertura, precio.mes) in proyecciones_exactas:
            continue
        base = proyeccion_base.get((normalizar_header(cliente_padre), precio.mes))
        if not base:
            continue
        site = normalizar_site(
            site_regularizado(cliente_padre, precio.campania)
            or (precio.site or '').strip()
            or sites_por_clave.get((cliente_padre, precio.campania))
            or sites_por_nombre.get(normalizar_header(cliente_padre))
            or 'Sin site'
        )
        valor = (base.horas_proyectadas or 0) * (precio.precio_final or 0)
        fila_clave = (site, cliente_padre, precio.campania, 'Horas')
        fila = next((item for item in filas if item['clave'] == fila_clave), None)
        if not fila:
            fila = {
                'clave': fila_clave, 'site': site, 'cliente': cliente_padre,
                'campania': precio.campania, 'campania_facturacion': precio.campania,
                'concepto': 'Horas', 'meses': {mes: 0 for mes in meses}, 'total': 0,
            }
            filas.append(fila)
        registrar_orden_alta(fila, precio)
        fila['meses'][precio.mes] += valor
        fila['total'] += valor
        total_general[precio.mes] += valor
        totales_por_site.setdefault(site, {mes: 0 for mes in meses})
        totales_por_site[site][precio.mes] += valor

    for precio in precios:
        valor = precio.importe_fijo_mensual or 0
        if valor <= 0:
            continue
        clave = (precio.cliente, precio.campania)
        site = (
            (precio.site or '').strip()
            or sites_por_clave.get(clave)
            or sites_por_nombre.get(normalizar_header(precio.campania))
            or sites_por_nombre.get(normalizar_header(precio.cliente))
            or 'Sin site'
        )
        site = normalizar_site(site)
        site = normalizar_site(site_regularizado(precio.cliente, precio.campania) or site)
        fila_clave = (site, precio.cliente, precio.campania, 'Fijo mensual')
        fila = next((item for item in filas if item['clave'] == fila_clave), None)
        if not fila:
            fila = {
                'clave': fila_clave,
                'site': site,
                'cliente': precio.cliente,
                'campania': precio.campania,
                'concepto': 'Fijo mensual',
                'meses': {mes: 0 for mes in meses},
                'total': 0,
            }
            filas.append(fila)
        registrar_orden_alta(fila, precio)
        fila['meses'][precio.mes] += valor
        fila['total'] += valor
        total_general[precio.mes] += valor
        totales_por_site.setdefault(site, {mes: 0 for mes in meses})
        totales_por_site[site][precio.mes] += valor

    # Variable se incorpora como un concepto adicional de la misma campaña.
    # El cruce ignora mayúsculas, minúsculas, acentos y alias de nocturnidad.
    variables_year = VariableCampania.query.filter(VariableCampania.year <= year).all()
    filas_horas = [item for item in filas if item['concepto'] == 'Horas']
    # La planilla aplica el porcentaje sobre toda la base facturable de la
    # campaña. Esto incluye el fijo mensual cuando existe, no solamente horas.
    filas_base_variable = [item for item in filas if item['concepto'] in ('Horas', 'Fijo mensual')]
    for base in filas_base_variable:
        for mes in meses:
            campania_base_variable = normalizar_nombre_variable(base['campania'])
            if campania_base_variable.endswith(' nocturnidad'):
                campania_base_variable = campania_base_variable[:-len(' nocturnidad')]
            candidatas = [item for item in variables_year
                if normalizar_nombre_variable(item.campania) == normalizar_nombre_variable(base['campania'])
                and item.mes.endswith(f'-{mes[-2:]}')
                and (
                    normalizar_header(item.cliente) == normalizar_header(base['cliente'])
                    or normalizar_nombre_variable(item.cliente) == normalizar_nombre_variable(base['campania'])
                    or normalizar_nombre_variable(item.cliente) == campania_base_variable
                )]
            variable = max(candidatas, key=lambda item: item.year, default=None)
            if not variable:
                continue
            valor = base['meses'][mes] * ((variable.porcentaje or 0) / 100)
            fila_clave = (base['site'], base['cliente'], base['campania'], 'Variable')
            fila = next((item for item in filas if item['clave'] == fila_clave), None)
            if not fila:
                fila = {
                    'clave': fila_clave, 'site': base['site'], 'cliente': base['cliente'],
                    'campania': base['campania'], 'concepto': 'Variable',
                    'campania_facturacion': base.get('campania_facturacion'),
                    'meses': {item: 0 for item in meses}, 'total': 0,
                }
                filas.append(fila)
            if base.get('orden_alta'):
                fila['orden_alta'] = min(fila.get('orden_alta', base['orden_alta']), base['orden_alta'])
            fila['meses'][mes] += valor
            fila['total'] += valor
            total_general[mes] += valor
            totales_por_site.setdefault(base['site'], {item: 0 for item in meses})
            totales_por_site[base['site']][mes] += valor

    # Tarifación es un concepto monetario independiente que integra
    # Facturación horas y participa de sus totales con su propio signo.
    tarifaciones = TarifacionCampania.query.filter(
        TarifacionCampania.year == year,
        TarifacionCampania.mes.in_(meses),
    ).all()
    for tarifacion in tarifaciones:
        valor = tarifacion.monto or 0
        base_coincidente = next((item for item in filas_horas
            if normalizar_nombre_variable(item['campania']) == normalizar_nombre_variable(tarifacion.campania)
            and (
                normalizar_header(item['cliente']) == normalizar_header(tarifacion.cliente)
                or normalizar_nombre_variable(item['campania']) == normalizar_nombre_variable(tarifacion.cliente)
            )), None)
        site = normalizar_site(base_coincidente['site'] if base_coincidente else ((tarifacion.site or '').strip() or 'Sin site'))
        cliente = base_coincidente['cliente'] if base_coincidente else tarifacion.cliente
        campania = base_coincidente['campania'] if base_coincidente else tarifacion.campania
        concepto = tarifacion.concepto or 'Tarifación'
        fila_clave = (site, cliente, campania, concepto)
        fila = next((item for item in filas if item['clave'] == fila_clave), None)
        if not fila:
            fila = {
                'clave': fila_clave, 'site': site, 'cliente': cliente,
                'campania': campania, 'concepto': concepto,
                'campania_facturacion': base_coincidente.get('campania_facturacion') if base_coincidente else tarifacion.campania,
                'cuenta_tarifacion': tarifacion.cliente,
                'meses': {mes: 0 for mes in meses}, 'total': 0,
            }
            filas.append(fila)
        registrar_orden_alta(fila, tarifacion)
        fila['meses'][tarifacion.mes] += valor
        fila['total'] += valor
        total_general[tarifacion.mes] += valor
        totales_por_site.setdefault(site, {mes: 0 for mes in meses})
        totales_por_site[site][tarifacion.mes] += valor

    # Next Gen: cantidades mensuales en USD valorizadas con el dólar de cada mes.
    dolares_next_gen = {r.mes: r.valor or 0 for r in NextGenDolar.query.filter_by(year=year).all()}
    productos_next_gen = NextGenProducto.query.filter_by(year=year).all()
    for producto in productos_next_gen:
        cotizacion = producto.cotizacion_aplicada
        if cotizacion is None:
            cotizacion = dolares_next_gen.get(producto.mes, 0)
        # Igual que el libro: conservar precisión por producto y redondear una
        # vez consolidada la campaña/mes. Redondear aquí altera el TOTAL CAT.
        valor = (producto.cantidad_usd or 0) * cotizacion
        base_coincidente = next((item for item in filas_horas
            if normalizar_nombre_variable(item['campania']) == normalizar_nombre_variable(producto.campania)
            and (
                normalizar_header(item['cliente']) == normalizar_header(producto.cliente)
                or normalizar_nombre_variable(item['campania']) == normalizar_nombre_variable(producto.cliente)
            )), None)
        site_base = base_coincidente['site'] if base_coincidente else (producto.site or '').strip()
        if normalizar_header(site_base) in ('', 'next gen', 'sin site'):
            site_base = site_original_next_gen(producto.cliente, producto.campania)
        site_base = site_regularizado(producto.cliente, producto.campania) or site_base
        site = normalizar_site(site_base)
        cliente = base_coincidente['cliente'] if base_coincidente else producto.cliente
        campania = base_coincidente['campania'] if base_coincidente else producto.campania
        fila_clave = (site, cliente, campania, 'Next Gen')
        fila = next((item for item in filas if item['clave'] == fila_clave), None)
        if not fila:
            fila = {
                'clave': fila_clave, 'site': site, 'cliente': cliente,
                'campania': campania, 'concepto': 'Next Gen',
                'campania_facturacion': producto.campania,
                'meses': {mes: 0 for mes in meses}, 'total': 0,
            }
            filas.append(fila)
        registrar_orden_alta(fila, producto)
        if producto.mes in fila['meses']:
            fila['meses'][producto.mes] += valor
            fila['total'] += valor
            total_general[producto.mes] += valor
            totales_por_site.setdefault(site, {mes: 0 for mes in meses})
            totales_por_site[site][producto.mes] += valor

    filas_ordenadas = []
    for site in sorted({fila['site'] for fila in filas}):
        grupo = sorted(
            [fila for fila in filas if fila['site'] == site],
            key=lambda item: (item['campania'], item['concepto']),
        )
        filas_ordenadas.extend(grupo)
        total_site = totales_por_site.get(site, {mes: 0 for mes in meses})
        filas_ordenadas.append({
            'site': site,
            'cliente': '',
            'campania': site,
            'concepto': 'Total',
            'tipo': 'total_site',
            'meses': total_site,
            'total': sum(total_site.values()),
        })

    return {
        'success': True,
        'year': year,
        'meses': meses_info,
        'filas': [
            {
                'site': ((regularizacion(fila.get('cliente'), fila.get('campania')).site
                          if regularizacion(fila.get('cliente'), fila.get('campania')) else None) or fila['site']),
                'cliente': ((regularizacion(fila.get('cliente'), fila.get('campania')).cliente_destino
                             if regularizacion(fila.get('cliente'), fila.get('campania')) else None)
                            or fila.get('cliente') or ''),
                'campania': (fila.get('cuenta_tarifacion') or (fila.get('campania_facturacion') if fila.get('concepto') == 'Next Gen' else
                            ((regularizacion(fila.get('cliente'), fila.get('campania')).campania_destino
                              if regularizacion(fila.get('cliente'), fila.get('campania')) else None)
                             or fila.get('campania_facturacion') or fila['campania']))),
                'origenes': ([{'cliente': fila.get('cliente') or '', 'campania': fila.get('campania') or ''}]
                             if fila.get('tipo', 'detalle') == 'detalle' else []),
                'concepto': fila['concepto'],
                'orden_alta': fila.get('orden_alta'),
                'tipo': fila.get('tipo', 'detalle'),
                # Se conserva precisión interna hasta consolidar la Cuenta.
                'meses': {mes: round(fila['meses'].get(mes, 0), 10) for mes in meses},
                'total': round(fila.get('total', 0), 10),
            }
            for fila in filas_ordenadas
        ],
        'total_general': {
            'meses': {mes: round(total_general.get(mes, 0), 10) for mes in meses},
            'total': round(sum(total_general.values()), 10),
        },
    }


@main_bp.route('/api/resumen-proyeccion', methods=['GET'])
@login_requerido
def api_resumen_proyeccion():
    year = int(request.args.get('year') or anio_operativo())
    data = construir_resumen_proyeccion_data(year)
    salida = consolidar_resumen_proyeccion(data)
    salida['filas_resumen'] = construir_filas_resumen_excel(data)
    grupos = {}
    asignaciones = AsignacionComercial.query.filter(
        AsignacionComercial.activa.is_(True),
        AsignacionComercial.grupo_facturacion.isnot(None),
        AsignacionComercial.grupo_facturacion != '',
    ).order_by(AsignacionComercial.grupo_facturacion, AsignacionComercial.cliente, AsignacionComercial.campania).all()
    grupos_por_cliente = {}
    for asignacion in asignaciones:
        grupos_por_cliente.setdefault(normalizar_header(asignacion.cliente), set()).add(asignacion.grupo_facturacion.strip())
    for asignacion in asignaciones:
        miembros = grupos.setdefault(asignacion.grupo_facturacion.strip(), {})
        clave = (normalizar_header(asignacion.cliente), normalizar_header(asignacion.campania))
        miembros[clave] = {
            'cliente': asignacion.cliente,
            'campania': asignacion.campania,
            'incluir_cliente': len(grupos_por_cliente.get(normalizar_header(asignacion.cliente), set())) == 1,
        }
    salida['grupos_filtro'] = [
        {'nombre': nombre, 'miembros': list(miembros.values())}
        for nombre, miembros in sorted(grupos.items(), key=lambda item: normalizar_header(item[0]))
    ]
    return jsonify(salida)


CONCEPTOS_RESUMEN = ('Horas', 'Variable Productividad', 'Next Gen', 'Tarifacion + otros')


def construir_filas_resumen_excel(data):
    """Replica la topología de RESUMEN: concepto, campaña, total y meses."""
    from app.resumen_layout import construir_formato_resumen
    return construir_formato_resumen(data)


@main_bp.route('/api/unificado')
@login_requerido
def api_unificado():
    from app.unificado import construir_unificado
    year = int(request.args.get('year') or anio_operativo())
    return jsonify(construir_unificado(construir_resumen_proyeccion_data(year)))


@main_bp.route('/api/unificado/exportar')
@login_requerido
def exportar_unificado():
    from openpyxl import Workbook
    from app.unificado import agregar_hoja_unificado, construir_unificado
    year = int(request.args.get('year') or anio_operativo())
    datos = construir_unificado(construir_resumen_proyeccion_data(year))
    libro = Workbook()
    libro.remove(libro.active)
    agregar_hoja_unificado(libro, datos)
    salida = io.BytesIO()
    libro.save(salida)
    salida.seek(0)
    return send_file(salida, as_attachment=True, download_name=f'Unificado_{year}.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@main_bp.route('/api/resumen-proyeccion/exportar', methods=['GET'])
@login_requerido
def exportar_resumen_proyeccion():
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from app.resumen_layout import construir_apoyo_resumen, formato

    year = int(request.args.get('year') or anio_operativo())
    data = construir_resumen_proyeccion_data(year)
    filas = construir_filas_resumen_excel(data)
    meses = data['meses']
    wb = Workbook(); ws = wb.active; ws.title = 'RESUMEN'
    nombres_meses = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
                     'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
    azul = PatternFill('solid', fgColor='D9E5F6'); oscuro = PatternFill('solid', fgColor='40536D')
    borde = Border(bottom=Side(style='thin', color='B7C5D8'))
    fila_cat = next(fila for fila in filas if fila['tipo'] == 'total_cat')
    # Celdas y posiciones coinciden con RESUMEN: cabecera en fila 5,
    # Gerencia C, concepto D, campaña E, año F y meses G:R.
    ws['C2'] = 'TOTAL GENERAL'
    ws['G3'] = sum(fila_cat['meses'][m['value']] for m in meses[:6])
    ws['E4'] = fila_cat['campania']; ws['F4'] = fila_cat['total']
    for indice, mes_info in enumerate(meses, 7):
        ws.cell(4, indice, fila_cat['meses'][mes_info['value']])
    for columna, valor in enumerate(['Comentario', None, 'Gerencia', None, 'Campaña ', year] + nombres_meses, 1):
        ws.cell(5, columna, valor)
    for celda in ws[4][:18]:
        celda.fill = oscuro; celda.font = Font(bold=True, color='FFFFFF')
    for celda in ws[5][:18]:
        celda.font = Font(bold=True); celda.fill = azul; celda.alignment = Alignment(horizontal='center')
    for fila in (item for item in filas if item['tipo'] != 'total_cat'):
        numero_fila = fila['fila_excel']
        for columna, valor in ((3, fila['site']), (4, fila['concepto']),
                               (5, fila['campania']), (6, fila['total'])):
            ws.cell(numero_fila, columna, valor or None if columna in (3, 4, 5) else valor)
        for columna, mes_info in enumerate(meses, 7):
            ws.cell(numero_fila, columna, fila['meses'][mes_info['value']])
        if fila['tipo'] in ('total_campania', 'total_grupo', 'total_detalle'):
            for celda in ws[numero_fila][:18]: celda.fill = azul; celda.font = Font(bold=True)
        for celda in ws[numero_fila][:18]: celda.border = borde
        for columna in range(6, 19):
            ws.cell(numero_fila, columna).number_format = '$ #,##0;[Red]-$ #,##0;$ 0'
    for numero, texto in formato().get('anotaciones', {}).items():
        ws.cell(int(numero), 19, 'BIBANK' if normalizar_header(texto) == 'bibank' else texto)
    for numero, texto in formato().get('comentarios', {}).items():
        ws.cell(int(numero), 1, texto)
    apoyo = construir_apoyo_resumen(data)
    for item in formato().get('apoyo', []):
        for columna, valor in enumerate(item['valores'], 21):
            ws.cell(item['fila'], columna, valor)
        if item['fila'] in apoyo:
            ws.cell(item['fila'], 25, apoyo[item['fila']])
    ws['Y5'] = 'ANUAL (FÓRMULA)'; ws['Y17'] = sum(apoyo.values())
    ws['S2'] = 0
    ws['S3'] = fila_cat['total'] - float(data['total_general'].get('total', 0) or 0)
    ws['T2'] = '#DIV/0!'; ws['T2'].data_type = 'e'
    for numero, titulo, valores_control in ((260, 'RESUMEN', fila_cat['meses']),
                                              (261, 'UNIFICADO', data['total_general']['meses'])):
        ws.cell(numero, 5, titulo)
        ws.cell(numero, 6, sum(float(valores_control.get(m['value'], 0) or 0) for m in meses))
        for columna, mes_info in enumerate(meses, 7):
            ws.cell(numero, columna, valores_control.get(mes_info['value'], 0))
    ws['F262'] = ws['F260'].value - ws['F261'].value
    for columna in range(7, 19):
        ws.cell(262, columna, ws.cell(260, columna).value - ws.cell(261, columna).value)
    ws.freeze_panes = 'G6'; ws.auto_filter.ref = 'A5:T257'
    for columna, ancho in {'A': 20, 'B': 4, 'C': 24, 'D': 28, 'E': 32, 'F': 20, 'S': 34, 'U': 22, 'V': 24, 'W': 30, 'X': 34, 'Y': 22}.items():
        ws.column_dimensions[columna].width = ancho
    for columna in range(7, 19): ws.column_dimensions[get_column_letter(columna)].width = 17
    salida = BytesIO(); wb.save(salida); salida.seek(0)
    return send_file(salida, as_attachment=True,
                     download_name=f'Facturacion_horas_RESUMEN_{year}.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@main_bp.route('/api/sites-proyeccion', methods=['POST'])
@edicion_requerida
def api_guardar_site_proyeccion():
    data = request.get_json(silent=True) or {}
    site = str(data.get('site') or '').strip()
    cliente_destino = str(data.get('cliente_destino') or '').strip()
    campania_destino = str(data.get('campania_destino') or '').strip()
    origenes = data.get('origenes') or [{'cliente': data.get('cliente'), 'campania': data.get('campania')}]
    if not site or not cliente_destino or not campania_destino:
        return jsonify({'success': False, 'errores': ['Site, cliente y campaña son obligatorios']}), 400
    existentes = SiteProyeccion.query.all()
    antes, despues = [], []
    for origen in origenes:
        cliente = str(origen.get('cliente') or '').strip()
        campania = str(origen.get('campania') or '').strip()
        if not cliente or not campania:
            continue
        clave_cliente = normalizar_header(cliente)
        clave_campania = normalizar_nombre_variable(campania)
        if clave_campania.endswith(' nocturnidad'):
            clave_campania = clave_campania[:-len(' nocturnidad')]
            campania = campania[:-len(' nocturnidad')].strip()
        registro = next((item for item in existentes
                         if normalizar_header(item.cliente) == clave_cliente
                         and normalizar_nombre_variable(item.campania) == clave_campania), None)
        antes.append(registro.to_dict() if registro else None)
        if not registro:
            registro = SiteProyeccion(cliente=cliente, campania=campania, site=site)
            db.session.add(registro)
            existentes.append(registro)
        registro.site = site
        registro.cliente_destino = cliente_destino
        registro.campania_destino = campania_destino
        db.session.flush()
        despues.append(registro.to_dict())
    if not despues:
        return jsonify({'success': False, 'errores': ['No se recibió ningún nombre de origen válido']}), 400
    registrar_historial(
        'edicion' if any(antes) else 'creacion', 'sites_proyeccion', None,
        f'Facturación horas > Regularización: {cliente_destino} / {campania_destino} → {site}',
        detalle=f'{len(despues)} identificación(es) de origen',
        antes={'sites_proyeccion': antes}, despues={'sites_proyeccion': despues},
    )
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Site, cliente y campaña actualizados; los nombres coincidentes se consolidaron'})


def consolidar_resumen_proyeccion(data):
    """Devuelve una sola fila por campaña con Horas + Variable + Tarifación."""
    meses = [item['value'] for item in data.get('meses', [])]
    detalles = [fila for fila in data.get('filas', []) if fila.get('tipo') != 'total_site']
    grupos = {}
    # Horas primero para conservar su cliente y site como datos principales.
    for fila in sorted(detalles, key=lambda item: (
        0 if item.get('concepto') == 'Horas' else 1,
        1 if normalizar_nombre_variable(item.get('campania')).endswith(' nocturnidad') else 0,
    )):
        clave = normalizar_nombre_variable(fila.get('campania'))
        if clave.endswith(' nocturnidad'):
            clave = clave[:-len(' nocturnidad')]
        clave = (normalizar_header(fila.get('cliente')), clave)
        grupo = grupos.setdefault(clave, {
            'site': fila.get('site') or '', 'cliente': fila.get('cliente') or '',
            'campania': fila.get('campania') or '', 'concepto': 'Consolidado',
            'tipo': 'detalle', 'meses': {mes: 0 for mes in meses}, 'total': 0,
            'conceptos': set(), 'origenes': [],
        })
        grupo['conceptos'].add(fila.get('concepto') or '')
        for origen in fila.get('origenes', []):
            if origen not in grupo['origenes']:
                grupo['origenes'].append(origen)
        for mes in meses:
            grupo['meses'][mes] += numero_seguro(fila.get('meses', {}).get(mes))

    filas = []
    totales_site = {}
    for grupo in grupos.values():
        total_crudo = sum(grupo['meses'].values())
        grupo['meses'] = {mes: redondear_moneda(valor) for mes, valor in grupo['meses'].items()}
        grupo['total'] = redondear_moneda(total_crudo)
        grupo['conceptos'] = sorted(concepto for concepto in grupo['conceptos'] if concepto)
        filas.append(grupo)
        site = grupo['site'] or 'Sin site'
        totales_site.setdefault(site, {mes: 0 for mes in meses})
        for mes in meses:
            totales_site[site][mes] += grupo['meses'][mes]

    salida = []
    for site in sorted(totales_site):
        salida.extend(sorted([fila for fila in filas if (fila['site'] or 'Sin site') == site], key=lambda item: item['campania']))
        meses_site = {mes: round(totales_site[site][mes], 2) for mes in meses}
        salida.append({
            'site': site, 'cliente': '', 'campania': site, 'concepto': 'Total',
            'tipo': 'total_site', 'meses': meses_site, 'total': round(sum(meses_site.values()), 2),
        })
    return {**data, 'filas': salida}


def numero_seguro(valor):
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return 0


def site_por_proyeccion(cliente, campania, sites_por_clave, sites_por_nombre):
    return (
        sites_por_clave.get((cliente, campania))
        or sites_por_nombre.get(normalizar_header(campania))
        or sites_por_nombre.get(normalizar_header(cliente))
        or 'Sin site'
    )


def aperturas_nocturnidad(proyeccion):
    horas = proyeccion.horas_proyectadas or 0
    dotacion = proyeccion.dotacion_requerida or 0
    porcentaje = proyeccion.porcentaje_nocturnidad or 0
    nombre_base = proyeccion.tipo_plp or proyeccion.campania
    if not proyeccion.tiene_nocturnidad or porcentaje <= 0:
        return [(nombre_base, horas, dotacion)]
    horas_nocturnas = horas * porcentaje / 100
    dotacion_nocturna = dotacion * porcentaje / 100
    return [
        (nombre_base, horas - horas_nocturnas, dotacion - dotacion_nocturna),
        (f'{nombre_base} nocturnidad', horas_nocturnas, dotacion_nocturna),
    ]


def construir_control_proyecciones_data(year):
    meses_info = opciones_meses_proyeccion(year)
    meses = [item['value'] for item in meses_info]
    asociaciones = AsignacionComercial.query.filter_by(activa=True).all()
    sites_por_clave = {}
    sites_por_nombre = {}
    for asignacion in asociaciones:
        site = asignacion.gerente or asignacion.jefe_site or 'Sin site'
        sites_por_clave.setdefault((asignacion.cliente, asignacion.campania), site)
        sites_por_nombre.setdefault(normalizar_header(asignacion.campania), site)
        sites_por_nombre.setdefault(normalizar_header(asignacion.cliente), site)

    # El control replica la pestaña Horas del Excel. Las filas PLP son un
    # desglose auxiliar de Personal y ya están contenidas en la matriz base.
    proyecciones = ProyeccionMatriz.query.filter(
        ProyeccionMatriz.mes.in_(meses),
        db.or_(ProyeccionMatriz.tipo_plp.is_(None), ProyeccionMatriz.tipo_plp == ''),
    ).order_by(
        ProyeccionMatriz.cliente,
        ProyeccionMatriz.campania,
        ProyeccionMatriz.mes,
    ).all()
    filas_por_clave = {}
    total_horas_crudo = {mes: 0 for mes in meses}
    total_dotaciones_crudo = {mes: 0 for mes in meses}
    for proyeccion in proyecciones:
        site = 'Personal' if proyeccion.tipo_plp else site_por_proyeccion(proyeccion.cliente, proyeccion.campania, sites_por_clave, sites_por_nombre)
        for nombre_campania, horas, dotacion in aperturas_nocturnidad(proyeccion):
            clave = (site, proyeccion.cliente, nombre_campania)
            fila = filas_por_clave.setdefault(clave, {
                'site': site,
                'cliente': proyeccion.cliente,
                'campania': nombre_campania,
                'horas': {mes: 0 for mes in meses},
                'dotaciones': {mes: 0 for mes in meses},
                'total_horas': 0,
                'total_dotaciones': 0,
            })
            fila['horas'][proyeccion.mes] += horas
            fila['dotaciones'][proyeccion.mes] += dotacion
            total_horas_crudo[proyeccion.mes] += horas
            total_dotaciones_crudo[proyeccion.mes] += dotacion

    filas = []
    total_horas = {mes: 0 for mes in meses}
    total_dotaciones = {mes: 0 for mes in meses}
    for clave in sorted(filas_por_clave):
        fila = filas_por_clave[clave]
        fila['horas'] = {mes: round(fila['horas'][mes], 2) for mes in meses}
        fila['dotaciones'] = {mes: round(fila['dotaciones'][mes], 2) for mes in meses}
        fila['total_horas'] = round(sum(fila['horas'].values()), 2)
        fila['total_dotaciones'] = round(sum(fila['dotaciones'].values()), 2)
        filas.append(fila)

    total_horas = total_horas_crudo
    total_dotaciones = total_dotaciones_crudo

    return {
        'filas': filas,
        'total_horas': {
            'meses': {mes: round(total_horas[mes], 2) for mes in meses},
            'total': round(sum(total_horas.values()), 2),
        },
        'total_dotaciones': {
            'meses': {mes: round(total_dotaciones[mes], 2) for mes in meses},
            'total': round(sum(total_dotaciones.values()), 2),
        },
    }


def normalizar_nombre_variable(valor):
    nombre = normalizar_header(nombre_campania_canonico(valor))
    for sufijo in (' nocturnos', ' nocturno', ' nocturna'):
        if nombre.endswith(sufijo):
            nombre = nombre[:-len(sufijo)] + ' nocturnidad'
    return nombre


def construir_variable_data(year):
    resumen_data = construir_resumen_proyeccion_data(year)
    meses_info = resumen_data['meses']
    meses = [item['value'] for item in meses_info]
    base_por_clave = {}

    for maestra in filas_maestras_proyeccion():
        clave = (normalizar_header(maestra['cliente']), normalizar_nombre_variable(maestra['campania']))
        base_por_clave[clave] = {
            'site': maestra['site'], 'cliente': maestra['cliente'],
            'campania': maestra['campania'], 'meses': {mes: 0 for mes in meses},
            'total_base': 0,
        }

    for fila in resumen_data['filas']:
        if fila.get('tipo') == 'total_site':
            continue
        if fila.get('concepto') not in ('Horas', 'Fijo mensual'):
            continue
        clave = (normalizar_header(fila.get('cliente')), normalizar_nombre_variable(fila.get('campania')))
        base = base_por_clave.setdefault(clave, {
            'site': fila.get('site') or '',
            'cliente': fila.get('cliente') or '',
            'campania': fila.get('campania') or '',
            'meses': {mes: 0 for mes in meses},
            'total_base': 0,
        })
        for mes in meses:
            base['meses'][mes] += numero_seguro(fila.get('meses', {}).get(mes))
        base['total_base'] += numero_seguro(fila.get('total'))

    variables = VariableCampania.query.filter(VariableCampania.year <= year).all()
    claves_base_normalizadas = {
        (normalizar_header(item['cliente']), normalizar_nombre_variable(item['campania']))
        for item in base_por_clave.values()
    }
    for variable in sorted(variables, key=lambda item: item.year, reverse=True):
        clave_normalizada = (normalizar_header(variable.cliente), normalizar_nombre_variable(variable.campania))
        if clave_normalizada in claves_base_normalizadas:
            continue
        base_por_clave[clave_normalizada] = {
            'site': variable.site or '',
            'cliente': variable.cliente,
            'campania': variable.campania,
            'meses': {mes: 0 for mes in meses},
            'total_base': 0,
        }
        claves_base_normalizadas.add(clave_normalizada)
    variables_por_clave = {
        (normalizar_header(variable.cliente), normalizar_nombre_variable(variable.campania), variable.mes): variable
        for variable in variables
    }

    filas = []
    total_general = {mes: 0 for mes in meses}
    for clave in sorted(base_por_clave):
        base = base_por_clave[clave]
        porcentajes = {}
        importes = {}
        total = 0
        for mes in meses:
            clave_variable = (normalizar_header(base['cliente']), normalizar_nombre_variable(base['campania']), mes)
            variable = variables_por_clave.get(clave_variable)
            heredado = False
            if not variable:
                numero_mes = mes[-2:]
                candidatas = [
                    item for item in variables
                    if normalizar_header(item.cliente) == normalizar_header(base['cliente'])
                    and normalizar_nombre_variable(item.campania) == normalizar_nombre_variable(base['campania'])
                    and item.year < year and item.mes.endswith(f'-{numero_mes}')
                ]
                variable = max(candidatas, key=lambda item: item.year, default=None)
                heredado = bool(variable)
            porcentaje = variable.porcentaje if variable else 0
            importe = redondear_moneda(base['meses'][mes] * (porcentaje / 100))
            porcentajes[mes] = round(porcentaje or 0, 2)
            importes[mes] = importe
            total += importe
            total_general[mes] += importe
        filas.append({
            'site': base['site'],
            'cliente': base['cliente'],
            'campania': base['campania'],
            'base_meses': {mes: round(base['meses'][mes], 2) for mes in meses},
            'porcentajes': porcentajes,
            'porcentajes_heredados': {
                mes: not bool(variables_por_clave.get((normalizar_header(base['cliente']), normalizar_nombre_variable(base['campania']), mes))) and bool(porcentajes[mes])
                for mes in meses
            },
            'meses': importes,
            'total_base': round(base['total_base'], 2),
            'total': round(total, 2),
        })

    return {
        'success': True,
        'year': year,
        'meses': meses_info,
        'campanias': [
            {
                'site': fila['site'],
                'cliente': fila['cliente'],
                'campania': fila['campania'],
                'label': f"{fila['site']} / {fila['cliente']} / {fila['campania']}",
            }
            for fila in filas
        ],
        'filas': filas,
        'total_general': {
            'meses': {mes: round(total_general.get(mes, 0), 2) for mes in meses},
            'total': round(sum(total_general.values()), 2),
        },
    }


def construir_tarifacion_data(year):
    resumen = construir_resumen_proyeccion_data(year)
    meses_info = resumen['meses']
    meses = [item['value'] for item in meses_info]
    bases = {}
    for maestra in filas_maestras_proyeccion():
        clave = (normalizar_header(maestra['cliente']), normalizar_nombre_variable(maestra['campania']))
        bases[clave] = {
            'site': maestra['site'], 'cliente': maestra['cliente'],
            'campania': maestra['campania'], 'meses': {mes: 0 for mes in meses},
        }
    for fila in resumen['filas']:
        if fila.get('tipo') == 'total_site':
            continue
        if fila.get('concepto') not in ('Horas', 'Fijo mensual'):
            continue
        clave = (normalizar_header(fila.get('cliente')), normalizar_nombre_variable(fila.get('campania')))
        base = bases.setdefault(clave, {
            'site': fila.get('site') or '', 'cliente': fila.get('cliente') or '',
            'campania': fila.get('campania') or '', 'meses': {mes: 0 for mes in meses},
        })
        for mes in meses:
            base['meses'][mes] += numero_seguro(fila.get('meses', {}).get(mes))
    registros = TarifacionCampania.query.filter_by(year=year).all()
    for registro in registros:
        clave = (normalizar_header(registro.cliente), normalizar_nombre_variable(registro.campania))
        bases.setdefault(clave, {
            'site': registro.site or '', 'cliente': registro.cliente,
            'campania': registro.campania, 'meses': {mes: 0 for mes in meses},
        })
    filas = []
    total_ajustado = {mes: 0 for mes in meses}
    for clave, base in sorted(bases.items()):
        propios = [r for r in registros if (normalizar_header(r.cliente), normalizar_nombre_variable(r.campania)) == clave]
        conceptos = sorted({r.concepto for r in propios}) or ['Tarifación']
        for concepto in conceptos:
            montos = {mes: 0 for mes in meses}
            for registro in propios:
                if registro.concepto == concepto and registro.mes in montos:
                    montos[registro.mes] += registro.monto or 0
            ajustados = {mes: redondear_moneda(base['meses'][mes] + montos[mes]) for mes in meses}
            for mes in meses:
                total_ajustado[mes] += ajustados[mes]
            filas.append({
                'site': base['site'], 'cliente': base['cliente'], 'campania': base['campania'],
                'concepto': concepto,
                'facturacion_horas': {mes: round(base['meses'][mes], 2) for mes in meses},
                'montos': {mes: round(montos[mes], 2) for mes in meses},
                'ajustados': ajustados,
                'total_monto': round(sum(montos.values()), 2),
                'total_ajustado': round(sum(ajustados.values()), 2),
            })
    return {'success': True, 'year': year, 'meses': meses_info, 'filas': filas,
            'total_ajustado': {'meses': total_ajustado, 'total': round(sum(total_ajustado.values()), 2)}}


@main_bp.route('/api/tarifaciones', methods=['GET'])
@login_requerido
def api_tarifaciones():
    year = int(request.args.get('year') or anio_operativo())
    return jsonify(construir_tarifacion_data(year))


@main_bp.route('/api/tarifaciones', methods=['POST'])
@edicion_requerida
def api_guardar_tarifacion():
    data = request.get_json(silent=True) or {}
    mes = mes_valido(data.get('mes'))
    cliente = str(data.get('cliente') or '').strip()
    campania = str(data.get('campania') or '').strip()
    concepto = str(data.get('concepto') or 'Tarifación').strip() or 'Tarifación'
    if not mes or not cliente or not campania:
        return jsonify({'success': False, 'errores': ['Cliente, campaña y mes son obligatorios']}), 400
    try:
        monto = parse_numero(data.get('monto'))
    except ValueError:
        return jsonify({'success': False, 'errores': ['El monto no es válido']}), 400
    registro = TarifacionCampania.query.filter_by(
        cliente=cliente, campania=campania, concepto=concepto, mes=mes,
    ).first()
    antes = registro.to_dict() if registro else None
    if not registro:
        registro = TarifacionCampania(cliente=cliente, campania=campania, concepto=concepto, mes=mes)
        db.session.add(registro)
    registro.site = str(data.get('site') or '').strip()
    registro.year = int(mes[:4])
    registro.monto = monto
    db.session.flush()
    registrar_historial(
        'edicion' if antes else 'creacion', 'tarifaciones', mes,
        f'Tarifación guardada: {cliente} / {campania} / {concepto} / {mes}',
        antes=antes, despues=registro.to_dict(),
    )
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Tarifación guardada y aplicada en Facturación horas'})


@main_bp.route('/api/tarifaciones/edicion-masiva', methods=['POST'])
@edicion_requerida
def api_edicion_masiva_tarifaciones():
    """Guarda una grilla de tarifaciones en una sola transacción."""
    data = request.get_json(silent=True) or {}
    entradas = data.get('cambios') if isinstance(data.get('cambios'), list) else []
    if not entradas:
        return jsonify({'success': False, 'errores': ['No hay cambios para guardar']}), 400
    if len(entradas) > 1000:
        return jsonify({'success': False, 'errores': ['La edición admite hasta 1000 importes por operación']}), 400

    errores = []
    cambios = []
    claves = set()
    for numero, entrada in enumerate(entradas, start=1):
        cliente = str(entrada.get('cliente') or '').strip()
        campania = str(entrada.get('campania') or '').strip()
        concepto = str(entrada.get('concepto') or 'Tarifación').strip() or 'Tarifación'
        site = str(entrada.get('site') or '').strip()
        mes = mes_valido(entrada.get('mes'))
        try:
            monto = parse_numero(entrada.get('monto'))
        except (TypeError, ValueError):
            monto = None
        clave = (cliente, campania, concepto, mes)
        if not cliente or not campania or not mes:
            errores.append(f'Celda {numero}: cliente, campaña y mes son obligatorios')
        elif monto is None:
            errores.append(f'Celda {numero}: el monto no es válido')
        elif clave in claves:
            errores.append(f'Celda {numero}: el importe está repetido')
        else:
            claves.add(clave)
            cambios.append((site, cliente, campania, concepto, mes, monto))
    if errores:
        return jsonify({'success': False, 'errores': errores[:30]}), 400

    antes = []
    despues = []
    for site, cliente, campania, concepto, mes, monto in cambios:
        registro = TarifacionCampania.query.filter_by(
            cliente=cliente, campania=campania, concepto=concepto, mes=mes,
        ).first()
        snapshot = registro.to_dict() if registro else None
        antes.append(snapshot)
        if monto == 0:
            if registro:
                db.session.delete(registro)
            despues.append(None)
            continue
        if not registro:
            registro = TarifacionCampania(
                cliente=cliente, campania=campania, concepto=concepto, mes=mes,
            )
            db.session.add(registro)
        registro.site = site
        registro.year = int(mes[:4])
        registro.monto = monto
        db.session.flush()
        despues.append(registro.to_dict())

    registrar_historial(
        'edicion', 'tarifaciones', str(data.get('year') or ''),
        f'Edición en grilla de tarifaciones: {len(cambios)} importe(s)',
        antes={'tarifaciones': antes}, despues={'tarifaciones': despues},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'{len(cambios)} importe(s) guardado(s) y aplicado(s) en Facturación horas',
    })


@main_bp.route('/api/tarifaciones/template', methods=['GET'])
@login_requerido
def api_template_tarifaciones():
    year = int(request.args.get('year') or anio_operativo())
    data = construir_tarifacion_data(year)
    headers = ['Cuenta', 'Site', 'Cliente', 'Concepto'] + [mes['label'] for mes in data['meses']]
    rows = [[fila['cliente'], fila['site'], fila['campania'], fila['concepto'],
             *[fila['montos'][mes['value']] for mes in data['meses']]] for fila in data['filas']]
    return Response(crear_xlsx(headers, rows),
                    content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="tarifaciones_{year}.xlsx"'})


@main_bp.route('/api/tarifaciones/importar', methods=['POST'])
@carga_requerida
def api_importar_tarifaciones():
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename:
        return jsonify({'success': False, 'errores': ['Seleccione el archivo de tarifación']}), 400
    year = int(request.form.get('year') or anio_operativo())
    try:
        contenido = archivo.read()
        filas = filas_desde_xlsx(contenido) if archivo.filename.lower().endswith('.xlsx') else filas_desde_csv(decodificar_texto_importacion(contenido))
    except Exception:
        return jsonify({'success': False, 'errores': ['No se pudo leer el archivo de tarifación']}), 400
    if len(filas) < 2:
        return jsonify({'success': False, 'errores': ['El archivo no contiene datos']}), 400
    headers = [normalizar_header(x) for x in filas[0]]
    idx_cuenta = next((i for i, h in enumerate(headers) if h == 'cuenta'), None)
    idx_site = next((i for i, h in enumerate(headers) if h == 'site'), None)
    idx_cliente = next((i for i, h in enumerate(headers) if h in ('cliente', 'campana', 'campania')), None)
    idx_concepto = next((i for i, h in enumerate(headers) if h == 'concepto'), None)
    columnas = {i: mes_plp_importado(v, year) for i, v in enumerate(filas[0])}
    columnas = {i: mes for i, mes in columnas.items() if mes}
    if idx_cliente is None or not columnas:
        return jsonify({'success': False, 'errores': ['Se esperan Cliente y columnas de enero a diciembre']}), 400
    guardados = []
    antes = []
    for fila in filas[1:]:
        celda = lambda i: fila[i] if i is not None and i < len(fila) else ''
        campania = str(celda(idx_cliente) or '').strip()
        if not campania:
            continue
        cliente = str(celda(idx_cuenta) or campania).strip()
        site = str(celda(idx_site) or '').strip()
        concepto = str(celda(idx_concepto) or 'Tarifación').strip() or 'Tarifación'
        for indice, mes in columnas.items():
            valor = celda(indice)
            if valor in (None, ''):
                continue
            try:
                monto = parse_numero(valor)
            except ValueError:
                continue
            registro = TarifacionCampania.query.filter_by(cliente=cliente, campania=campania, concepto=concepto, mes=mes).first()
            antes.append(registro.to_dict() if registro else None)
            if not registro:
                registro = TarifacionCampania(cliente=cliente, campania=campania, concepto=concepto, mes=mes)
                db.session.add(registro)
            registro.site, registro.year, registro.monto = site, year, monto
            guardados.append(registro)
    if not guardados:
        return jsonify({'success': False, 'errores': ['No se encontraron importes para guardar']}), 400
    db.session.flush()
    registrar_historial(
        'importacion', 'tarifaciones', str(year),
        f'Importación de tarifaciones {year}: {len(guardados)} importe(s)',
        antes={'tarifaciones': antes},
        despues={'tarifaciones': [item.to_dict() for item in guardados]},
    )
    db.session.commit()
    return jsonify({'success': True, 'mensaje': f'{len(guardados)} importe(s) de tarifación importado(s) para {year}'})


@main_bp.route('/api/variables', methods=['GET'])
@login_requerido
def api_variables():
    year = int(request.args.get('year') or anio_operativo())
    return jsonify(construir_variable_data(year))


def construir_next_gen_data(year):
    meses_info = opciones_meses_proyeccion(year)
    meses = [item['value'] for item in meses_info]
    dolares = {mes: 0 for mes in meses}
    for registro in NextGenDolar.query.filter_by(year=year).all():
        if registro.mes in dolares:
            dolares[registro.mes] = round(registro.valor or 0, 4)
    registros = NextGenProducto.query.filter_by(year=year).all()
    grupos = {}
    for registro in registros:
        site_registro = registro.site or site_original_next_gen(registro.cliente, registro.campania)
        clave = (site_registro, registro.cliente, registro.campania, registro.producto)
        grupo = grupos.setdefault(clave, {
            'site': site_registro, 'cliente': registro.cliente,
            'campania': registro.campania, 'producto': registro.producto,
            'usd': {mes: 0 for mes in meses}, 'pesos': {mes: 0 for mes in meses},
        })
        if registro.mes in grupo['usd']:
            grupo['usd'][registro.mes] += registro.cantidad_usd or 0
    filas = []
    total_pesos = {mes: 0 for mes in meses}
    total_usd = {mes: 0 for mes in meses}
    for grupo in grupos.values():
        for mes in meses:
            grupo['pesos'][mes] = redondear_moneda(grupo['usd'][mes] * dolares[mes])
            total_pesos[mes] += grupo['pesos'][mes]
            total_usd[mes] += grupo['usd'][mes]
        grupo['total_usd'] = round(sum(grupo['usd'].values()), 2)
        grupo['total_pesos'] = round(sum(grupo['pesos'].values()), 2)
        filas.append(grupo)
    filas.sort(key=lambda item: (normalizar_header(item['cliente']), normalizar_header(item['campania']), normalizar_header(item['producto'])))
    return {
        'success': True, 'year': year, 'meses': meses_info, 'dolares': dolares,
        'filas': filas,
        'total_usd': {'meses': {mes: round(valor, 2) for mes, valor in total_usd.items()}, 'total': round(sum(total_usd.values()), 2)},
        'total_pesos': {'meses': {mes: round(valor, 2) for mes, valor in total_pesos.items()}, 'total': round(sum(total_pesos.values()), 2)},
    }


@main_bp.route('/api/next-gen', methods=['GET', 'POST'])
@edicion_si_mutacion_requerida
def api_next_gen():
    if request.method == 'GET':
        year = int(request.args.get('year') or anio_operativo())
        return jsonify(construir_next_gen_data(year))
    data = request.get_json(silent=True) or {}
    mes = mes_valido(data.get('mes'))
    if not mes:
        return jsonify({'success': False, 'errores': ['El mes no es válido']}), 400
    if data.get('tipo') == 'dolar':
        try:
            valor = parse_numero(data.get('valor'))
        except ValueError:
            return jsonify({'success': False, 'errores': ['El valor del dólar no es válido']}), 400
        registro = NextGenDolar.query.filter_by(mes=mes).first()
        antes = registro.to_dict() if registro else None
        if not registro:
            registro = NextGenDolar(year=int(mes[:4]), mes=mes)
            db.session.add(registro)
        registro.valor = valor
        db.session.flush()
        despues = {**registro.to_dict(), 'tipo_registro': 'dolar'}
        if antes:
            antes = {**antes, 'tipo_registro': 'dolar'}
        registrar_historial('edicion' if antes else 'creacion', 'next_gen', mes,
                            f'Next Gen > Dólar actualizado: {mes} = {valor}', antes=antes, despues=despues)
    else:
        cliente = str(data.get('cliente') or '').strip()
        campania = str(data.get('campania') or '').strip()
        producto = str(data.get('producto') or '').strip()
        if not cliente or not campania or not producto:
            return jsonify({'success': False, 'errores': ['Cliente, campaña y producto son obligatorios']}), 400
        try:
            cantidad = parse_numero(data.get('cantidad_usd'))
        except ValueError:
            return jsonify({'success': False, 'errores': ['La cantidad en USD no es válida']}), 400
        registro = NextGenProducto.query.filter_by(cliente=cliente, campania=campania, producto=producto, mes=mes).first()
        antes = registro.to_dict() if registro else None
        if not registro:
            registro = NextGenProducto(cliente=cliente, campania=campania, producto=producto, mes=mes, year=int(mes[:4]))
            db.session.add(registro)
        registro.site = str(data.get('site') or '').strip()
        registro.cantidad_usd = cantidad
        db.session.flush()
        despues = {**registro.to_dict(), 'tipo_registro': 'producto'}
        if antes:
            antes = {**antes, 'tipo_registro': 'producto'}
        registrar_historial('edicion' if antes else 'creacion', 'next_gen', mes,
                            f'Next Gen > Producto: {cliente} / {campania} / {producto} / {mes}', antes=antes, despues=despues)
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Next Gen guardado y aplicado en Facturación horas'})


@main_bp.route('/api/next-gen/edicion-masiva', methods=['POST'])
@edicion_requerida
def api_edicion_masiva_next_gen():
    """Guarda dólares y cantidades USD editados en la grilla en una transacción."""
    data = request.get_json(silent=True) or {}
    entradas = data.get('cambios') if isinstance(data.get('cambios'), list) else []
    if not entradas:
        return jsonify({'success': False, 'errores': ['No hay cambios para guardar']}), 400
    if len(entradas) > 2000:
        return jsonify({'success': False, 'errores': ['La edición admite hasta 2000 celdas por operación']}), 400
    try:
        year = int(data.get('year'))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['El año no es válido']}), 400

    errores = []
    cambios = []
    claves = set()
    for numero, entrada in enumerate(entradas, start=1):
        tipo = str(entrada.get('tipo') or '').strip().lower()
        mes = mes_valido(entrada.get('mes'))
        if not mes or int(mes[:4]) != year:
            errores.append(f'Celda {numero}: el mes no corresponde al año seleccionado')
            continue
        if tipo == 'dolar':
            try:
                valor = parse_numero(entrada.get('valor'))
            except (TypeError, ValueError):
                valor = None
            clave = ('dolar', mes)
            if valor is None:
                errores.append(f'Celda {numero}: el valor del dólar no es válido')
            elif clave in claves:
                errores.append(f'Celda {numero}: el dólar del mes está repetido')
            else:
                claves.add(clave)
                cambios.append({'tipo': tipo, 'mes': mes, 'valor': valor})
            continue
        if tipo != 'producto':
            errores.append(f'Celda {numero}: el tipo de cambio no es válido')
            continue
        site = str(entrada.get('site') or '').strip()
        cliente = str(entrada.get('cliente') or '').strip()
        campania = str(entrada.get('campania') or '').strip()
        producto = str(entrada.get('producto') or '').strip()
        try:
            cantidad = parse_numero(entrada.get('cantidad_usd'))
        except (TypeError, ValueError):
            cantidad = None
        clave = ('producto', cliente, campania, producto, mes)
        if not cliente or not campania or not producto:
            errores.append(f'Celda {numero}: cliente, campaña y producto son obligatorios')
        elif cantidad is None:
            errores.append(f'Celda {numero}: la cantidad en USD no es válida')
        elif clave in claves:
            errores.append(f'Celda {numero}: la cantidad del producto está repetida')
        else:
            claves.add(clave)
            cambios.append({
                'tipo': tipo, 'site': site, 'cliente': cliente, 'campania': campania,
                'producto': producto, 'mes': mes, 'cantidad_usd': cantidad,
            })
    if errores:
        return jsonify({'success': False, 'errores': errores[:30]}), 400

    antes = []
    despues = []
    for cambio in cambios:
        if cambio['tipo'] == 'dolar':
            registro = NextGenDolar.query.filter_by(mes=cambio['mes']).first()
            previo = {**registro.to_dict(), 'tipo_registro': 'dolar'} if registro else None
            if not registro:
                registro = NextGenDolar(year=year, mes=cambio['mes'])
                db.session.add(registro)
            registro.valor = cambio['valor']
            tipo_registro = 'dolar'
        else:
            registro = NextGenProducto.query.filter_by(
                cliente=cambio['cliente'], campania=cambio['campania'],
                producto=cambio['producto'], mes=cambio['mes'],
            ).first()
            previo = {**registro.to_dict(), 'tipo_registro': 'producto'} if registro else None
            if not registro:
                registro = NextGenProducto(
                    cliente=cambio['cliente'], campania=cambio['campania'],
                    producto=cambio['producto'], year=year, mes=cambio['mes'],
                )
                db.session.add(registro)
            registro.site = cambio['site']
            registro.cantidad_usd = cambio['cantidad_usd']
            tipo_registro = 'producto'
        antes.append(previo)
        db.session.flush()
        despues.append({**registro.to_dict(), 'tipo_registro': tipo_registro})

    registrar_historial(
        'edicion', 'next_gen', str(year),
        f'Edición en grilla de Next Gen: {len(cambios)} celda(s)',
        antes={'next_gen': antes}, despues={'next_gen': despues},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'{len(cambios)} cambio(s) guardado(s), valorizado(s) y aplicado(s) en Facturación horas',
        'next_gen': construir_next_gen_data(year),
    })


@main_bp.route('/api/next-gen/template', methods=['GET'])
@login_requerido
def api_template_next_gen():
    year = int(request.args.get('year') or anio_operativo())
    data = construir_next_gen_data(year)
    headers = ['CLIENTE'] + [mes['label'] for mes in data['meses']]
    rows = [[fila['producto'], *[fila['usd'][mes['value']] for mes in data['meses']]] for fila in data['filas']]
    if not rows:
        rows = [['APM - TERMINAL 4', *([0] * 12)]]
    return Response(crear_xlsx(headers, rows),
                    content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="next_gen_{year}.xlsx"'})


@main_bp.route('/api/next-gen/importar', methods=['POST'])
@carga_requerida
def api_importar_next_gen():
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename:
        return jsonify({'success': False, 'errores': ['Seleccione el archivo de Next Gen']}), 400
    year = int(request.form.get('year') or anio_operativo())
    try:
        contenido = archivo.read()
        if archivo.filename.lower().endswith('.xlsx'):
            filas = filas_desde_xlsx(contenido)
        elif archivo.filename.lower().endswith('.csv'):
            filas = filas_desde_csv(decodificar_texto_importacion(contenido))
        else:
            return jsonify({'success': False, 'errores': ['Use un archivo .xlsx o .csv']}), 400
    except Exception:
        return jsonify({'success': False, 'errores': ['No se pudo leer el archivo de Next Gen']}), 400
    if len(filas) < 2:
        return jsonify({'success': False, 'errores': ['El archivo no contiene datos']}), 400
    headers = [normalizar_header(x) for x in filas[0]]
    idx_cuenta = next((i for i, h in enumerate(headers) if h == 'cuenta'), None)
    idx_site = next((i for i, h in enumerate(headers) if h == 'site'), None)
    idx_cliente_simple = next((i for i, h in enumerate(headers) if h == 'cliente'), None)
    idx_campania = next((i for i, h in enumerate(headers) if h in ('campana', 'campania')), None)
    idx_producto = next((i for i, h in enumerate(headers) if h == 'producto'), None)
    if idx_producto is None:
        idx_producto = idx_cliente_simple
    columnas = {i: mes_plp_importado(v, year) for i, v in enumerate(filas[0])}
    columnas = {i: mes for i, mes in columnas.items() if mes}
    if idx_producto is None or not columnas:
        return jsonify({'success': False, 'errores': ['Se esperan CLIENTE y los doce meses']}), 400
    aliases = {normalizar_header(clave): valor for clave, valor in {
        'APM - TERMINAL 4': 'APM - TERMINAL 4', 'BAPRO': 'BAPRO',
        'BCO. CREDICOOP': 'Banco Credicoop', 'LIFE': 'LIFE',
        'CONSUMER SANTANDER': 'Santander Consumer', 'J&J': 'Johnson & Johnson',
        'LIBRA': 'LIBRA', 'LEIVA JOYAS': 'Leiva Joyas', 'M & W': 'M & W',
        'MAR SALVAJE': 'MAR SALVAJE', 'MIRGOR - SC': 'Mirgor',
        'MIRGOR - TRADE IN': 'Mirgor BBTI', 'OPEN PAY': 'OpenPay',
        'SPV SEG.': 'Supervielle Seguros', 'SHIP NOW': 'SHIP NOW',
        'YAMAHA': 'Yamaha', 'DASC - ADVAL': 'DASC - ADVAL',
        'BSF CARREFOUR': 'Carrefour', 'BIBANK': 'Bi Bank', 'ALMUNDO': 'Almundo',
        'ANDREANI': 'ANDREANI',
    }.items()}
    campanias_base = construir_variable_data(year).get('campanias', [])
    antes, guardados = [], []
    for fila in filas[1:]:
        celda = lambda i: fila[i] if i is not None and i < len(fila) else ''
        producto_nombre = str(celda(idx_producto) or '').strip()
        if not producto_nombre:
            continue
        es_dolar = normalizar_header(producto_nombre) in ('valor dolar', 'dolar')
        existente = next((r for r in NextGenProducto.query.filter_by(year=year).all()
                          if normalizar_header(r.producto) == normalizar_header(producto_nombre)), None)
        cuenta_archivo = str(celda(idx_cuenta) or '').strip() if idx_cuenta is not None else ''
        campania_archivo = str(celda(idx_campania) or '').strip() if idx_campania is not None else ''
        canonica = aliases.get(normalizar_header(producto_nombre), campania_archivo or producto_nombre)
        base = next((item for item in campanias_base
                     if normalizar_nombre_variable(item['campania']) == normalizar_nombre_variable(canonica)), None)
        cliente = existente.cliente if existente else (cuenta_archivo or (base['cliente'] if base else canonica))
        campania = existente.campania if existente else (campania_archivo or (base['campania'] if base else canonica))
        site = existente.site if existente else (str(celda(idx_site) or '').strip() if idx_site is not None else (base['site'] if base else ''))
        for indice, mes in columnas.items():
            valor = celda(indice)
            if valor in (None, ''):
                continue
            try:
                numero = parse_numero(valor)
            except ValueError:
                continue
            if es_dolar:
                registro = NextGenDolar.query.filter_by(mes=mes).first()
                previo = registro.to_dict() if registro else None
                if not registro:
                    registro = NextGenDolar(year=year, mes=mes)
                    db.session.add(registro)
                registro.valor = numero
                antes.append({**previo, 'tipo_registro': 'dolar'} if previo else None)
                guardados.append(registro)
            else:
                registro = NextGenProducto.query.filter_by(cliente=cliente, campania=campania, producto=producto_nombre, mes=mes).first()
                previo = registro.to_dict() if registro else None
                if not registro:
                    registro = NextGenProducto(cliente=cliente, campania=campania, producto=producto_nombre, year=year, mes=mes)
                    db.session.add(registro)
                registro.site = site
                registro.cantidad_usd = numero
                antes.append({**previo, 'tipo_registro': 'producto'} if previo else None)
                guardados.append(registro)
    if not guardados:
        return jsonify({'success': False, 'errores': ['No se encontraron valores para importar']}), 400
    db.session.flush()
    despues = [{**item.to_dict(), 'tipo_registro': 'dolar' if isinstance(item, NextGenDolar) else 'producto'} for item in guardados]
    registrar_historial('importacion', 'next_gen', str(year),
                        f'Next Gen > Importación {year}: {len(guardados)} valor(es)',
                        antes={'next_gen': antes}, despues={'next_gen': despues})
    db.session.commit()
    return jsonify({'success': True, 'mensaje': f'{len(guardados)} valor(es) de Next Gen importado(s) para {year}'})


@main_bp.route('/api/variables/template', methods=['GET'])
@login_requerido
def api_template_variables():
    year = int(request.args.get('year') or anio_operativo())
    data = construir_variable_data(year)
    meses = data['meses']
    headers = ['Cuenta', 'Site', 'Cliente'] + [mes['label'] for mes in meses]
    rows = [
        [
            fila['cliente'],
            fila['site'],
            fila['campania'],
            *[fila.get('porcentajes', {}).get(mes['value'], 0) for mes in meses],
        ]
        for fila in data['filas']
    ]
    contenido = crear_xlsx(headers, rows)
    return Response(
        contenido,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename="variables_{year}.xlsx"'},
    )


@main_bp.route('/api/variables/importar', methods=['POST'])
@carga_requerida
def api_importar_variables():
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename:
        return jsonify({'success': False, 'errores': ['Seleccione el archivo de variables']}), 400
    try:
        year = int(request.form.get('year') or anio_operativo())
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['El año no es válido']}), 400
    try:
        contenido = archivo.read()
        if archivo.filename.lower().endswith('.xlsx'):
            filas_archivo = filas_desde_xlsx(contenido)
        elif archivo.filename.lower().endswith('.csv'):
            filas_archivo = filas_desde_csv(decodificar_texto_importacion(contenido))
        else:
            return jsonify({'success': False, 'errores': ['Use un archivo .xlsx o .csv']}), 400
    except Exception:
        return jsonify({'success': False, 'errores': ['No se pudo leer el archivo de variables']}), 400
    if len(filas_archivo) < 2:
        return jsonify({'success': False, 'errores': ['El archivo no contiene datos']}), 400

    headers = [normalizar_header(valor) for valor in filas_archivo[0]]
    indice_cuenta = next((i for i, h in enumerate(headers) if h in ('cuenta', 'cliente')), None)
    indice_site = next((i for i, h in enumerate(headers) if h == 'site'), None)
    indice_nombre = next((i for i, h in enumerate(headers) if h in ('campana', 'campania')), None)
    if indice_nombre is None:
        indices_cliente = [i for i, h in enumerate(headers) if h == 'cliente']
        indice_nombre = indices_cliente[-1] if indices_cliente else None
    columnas_meses = {}
    for indice, header in enumerate(filas_archivo[0]):
        mes = mes_plp_importado(header, year)
        if mes:
            columnas_meses[indice] = mes
    if indice_nombre is None or not columnas_meses:
        return jsonify({'success': False, 'errores': ['Se esperan Cuenta/Cliente, Campaña o Cliente identificador y columnas mensuales']}), 400

    base = construir_variable_data(year)
    campanias_base = base['campanias']
    antes = []
    guardadas = []
    omitidas = []
    for numero_fila, fila in enumerate(filas_archivo[1:], start=2):
        if not any(str(valor or '').strip() for valor in fila):
            continue
        celda = lambda indice: fila[indice] if indice is not None and indice < len(fila) else ''
        nombre = str(celda(indice_nombre) or '').strip()
        cuenta = str(celda(indice_cuenta) or '').strip()
        if not nombre:
            omitidas.append(f'Fila {numero_fila}: falta el identificador de campaña')
            continue
        nombre_normalizado = normalizar_nombre_variable(nombre)
        candidatas = [item for item in campanias_base if normalizar_nombre_variable(item['campania']) == nombre_normalizado]
        if cuenta:
            por_cuenta = [item for item in candidatas if normalizar_header(item['cliente']) == normalizar_header(cuenta)]
            candidatas = por_cuenta or candidatas
        if len(candidatas) == 1:
            campania = candidatas[0]
        else:
            campania = {
                'site': str(celda(indice_site) or '').strip(),
                'cliente': cuenta or nombre,
                'campania': nombre,
            }
        for indice, mes in columnas_meses.items():
            valor = celda(indice)
            if valor in (None, ''):
                continue
            try:
                porcentaje = parse_numero(valor)
                if 0 < abs(porcentaje) <= 1:
                    porcentaje *= 100
            except ValueError:
                omitidas.append(f'Fila {numero_fila}, {mes}: porcentaje inválido')
                continue
            variable = VariableCampania.query.filter_by(
                cliente=campania['cliente'], campania=campania['campania'], mes=mes,
            ).first()
            antes.append(variable.to_dict() if variable else None)
            if not variable:
                variable = VariableCampania(cliente=campania['cliente'], campania=campania['campania'], mes=mes)
                db.session.add(variable)
            variable.site = campania['site']
            variable.year = year
            variable.porcentaje = porcentaje
            guardadas.append(variable)
    if not guardadas:
        return jsonify({'success': False, 'errores': omitidas[:30] or ['No hubo campañas coincidentes con Facturación horas']}), 400
    db.session.flush()
    registrar_historial(
        'importacion', 'variables', str(year),
        f'Importación de variables {year}: {len(guardadas)} porcentaje(s)',
        antes={'variables': antes},
        despues={'variables': [item.to_dict() for item in guardadas]},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'{len(guardadas)} porcentaje(s) importado(s) para {year}',
        'omitidas': omitidas[:30],
    })


METRICAS_NOTIFICACIONES_PROYECCION = (
    ('dotacion_requerida', 'Dotación requerida', 'numero'),
    ('horas_proyectadas', 'Horas por cambio de dotación', 'numero'),
    ('precio_base', 'Precio base', 'moneda'),
    ('alcance', 'Alcance del precio', 'porcentaje'),
    ('precio_final', 'Precio final', 'moneda'),
    ('facturacion_horas', 'Facturación por horas', 'moneda'),
    ('importe_fijo', 'Importe fijo', 'moneda'),
    ('variable_porcentaje', 'Variable', 'porcentaje'),
    ('variable_importe', 'Facturación variable', 'moneda'),
    ('tarifacion', 'Tarifación', 'moneda'),
    ('total_proyectado', 'Facturación total proyectada', 'moneda'),
)


def mes_anterior_proyeccion(mes):
    fecha = datetime.strptime(f'{mes}-01', '%Y-%m-%d').date()
    anterior = fecha.replace(day=1) - timedelta(days=1)
    return anterior.strftime('%Y-%m')


def formato_cambio_proyeccion(valor, tipo):
    numero = numero_seguro(valor)
    texto = f'{abs(numero):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    signo = '-' if numero < 0 else ''
    if tipo == 'moneda':
        return f'{signo}$ {texto}'
    if tipo == 'porcentaje':
        return f'{signo}{texto}%'
    return f'{signo}{texto}'


def lectura_cambio_proyeccion(movimiento, impacto, comparacion):
    horas = comparacion['horas_proyectadas']['diferencia']
    precio = comparacion['precio_final']['diferencia']
    dotacion = comparacion['dotacion_requerida']['diferencia']
    if movimiento == 'alta':
        return 'Alta de campaña respecto del mes anterior.'
    if movimiento == 'baja':
        return 'Baja completa de campaña respecto del mes anterior.'
    if impacto < -0.005:
        if horas < -0.005 and precio > 0.005:
            return 'El aumento de precio compensa parte de la baja de horas.'
        if horas < -0.005 and abs(precio) <= 0.005:
            return 'Baja real por menor volumen de horas; el precio no cambió.'
        if precio < -0.005 and horas > 0.005:
            return 'La suba de horas no alcanza a compensar la baja de precio.'
        if precio < -0.005:
            return 'Baja real impulsada por una reducción de precio.'
        if dotacion < -0.005:
            return 'Baja real asociada a una menor dotación.'
        return 'Baja neta de la facturación proyectada.'
    if impacto > 0.005:
        if horas > 0.005 and precio < -0.005:
            return 'La suba de horas compensa la baja de precio.'
        if horas > 0.005 and abs(precio) <= 0.005:
            return 'Suba real por mayor volumen de horas; el precio no cambió.'
        if precio > 0.005 and horas < -0.005:
            return 'El aumento de precio supera la baja de horas.'
        if precio > 0.005:
            return 'Suba real impulsada por un aumento de precio.'
        if dotacion > 0.005:
            return 'Suba real asociada a una mayor dotación.'
        return 'Suba neta de la facturación proyectada.'
    return 'Hay una redistribución de componentes sin impacto neto relevante.'


def consolidar_notificaciones_por_cliente(notificaciones):
    grupos = {}
    for item in notificaciones:
        cliente_normalizado = normalizar_header(item['cliente'])
        cliente_consolidado = 'Personal' if cliente_normalizado.startswith('personal') else item['cliente']
        clave = (item['mes'], normalizar_header(cliente_consolidado))
        grupo = grupos.setdefault(clave, {
            'id': f"{item['mes']}|{normalizar_header(cliente_consolidado)}",
            'mes': item['mes'], 'mes_label': item['mes_label'],
            'mes_anterior': item['mes_anterior'], 'mes_anterior_label': item['mes_anterior_label'],
            'cliente': cliente_consolidado, 'campania': cliente_consolidado,
            'sites': set(), 'servicios': [], 'metricas_cambiadas': set(),
        })
        grupo['sites'].add(item['site'] or 'Sin site')
        grupo['servicios'].append(item)
        grupo['metricas_cambiadas'].update(cambio['metrica'] for cambio in item['cambios'])

    salida = []
    for grupo in grupos.values():
        servicios = grupo['servicios']
        servicios_resumen = [
            item for item in servicios
            if abs(numero_seguro(item['comparacion']['precio_final']['anterior'])) > 0.005
            or abs(numero_seguro(item['comparacion']['precio_final']['actual'])) > 0.005
            or abs(numero_seguro(item['facturacion_anterior'])) > 0.005
            or abs(numero_seguro(item['facturacion_actual'])) > 0.005
        ] or servicios
        comparacion = {}
        for metrica in ('dotacion_requerida', 'horas_proyectadas', 'total_proyectado'):
            anterior = sum(numero_seguro(item['comparacion'][metrica]['anterior']) for item in servicios_resumen)
            actual = sum(numero_seguro(item['comparacion'][metrica]['actual']) for item in servicios_resumen)
            comparacion[metrica] = {
                'anterior': round(anterior, 4), 'actual': round(actual, 4),
                'diferencia': round(actual - anterior, 4),
            }

        horas_anterior = comparacion['horas_proyectadas']['anterior']
        horas_actual = comparacion['horas_proyectadas']['actual']
        valor_anterior = sum(
            numero_seguro(item['comparacion']['horas_proyectadas']['anterior'])
            * numero_seguro(item['comparacion']['precio_final']['anterior'])
            for item in servicios_resumen
        )
        valor_actual = sum(
            numero_seguro(item['comparacion']['horas_proyectadas']['actual'])
            * numero_seguro(item['comparacion']['precio_final']['actual'])
            for item in servicios_resumen
        )
        precios_anteriores = [numero_seguro(item['comparacion']['precio_final']['anterior']) for item in servicios_resumen]
        precios_actuales = [numero_seguro(item['comparacion']['precio_final']['actual']) for item in servicios_resumen]
        precio_anterior = valor_anterior / horas_anterior if abs(horas_anterior) > 0.0001 else (
            sum(precios_anteriores) / len(precios_anteriores) if precios_anteriores else 0
        )
        precio_actual = valor_actual / horas_actual if abs(horas_actual) > 0.0001 else (
            sum(precios_actuales) / len(precios_actuales) if precios_actuales else 0
        )
        comparacion['precio_final'] = {
            'anterior': round(precio_anterior, 4), 'actual': round(precio_actual, 4),
            'diferencia': round(precio_actual - precio_anterior, 4),
        }

        impacto = comparacion['total_proyectado']['diferencia']
        estados_servicios = {item['estado'] for item in servicios}
        if abs(impacto) > 0.005:
            estado = 'positiva' if impacto > 0 else 'negativa'
        elif len(estados_servicios) > 1:
            estado = 'mixta'
        else:
            estado = next(iter(estados_servicios))
        principales = sorted(servicios, key=lambda item: abs(item['impacto_facturacion']), reverse=True)[:3]
        direccion = 'Suba' if impacto > 0 else 'Baja' if impacto < 0 else 'Variación'
        detalle_principal = ', '.join(
            f"{item['campania']} ({formato_cambio_proyeccion(item['impacto_facturacion'], 'moneda')})"
            for item in principales
        )
        if len(servicios) == 1:
            lectura = servicios[0]['lectura']
        elif 'positiva' in estados_servicios and 'negativa' in estados_servicios:
            lectura = f'{direccion} neta con redistribución interna. Principales servicios: {detalle_principal}.'
        else:
            lectura = f'{direccion} consolidada del cliente. Principales servicios: {detalle_principal}.'

        cambios = []
        for metrica, etiqueta, tipo in (
            ('dotacion_requerida', 'Dotación requerida', 'numero'),
            ('horas_proyectadas', 'Horas por cambio de dotación', 'numero'),
            ('precio_final', 'Precio promedio ponderado', 'moneda'),
            ('total_proyectado', 'Facturación total proyectada', 'moneda'),
        ):
            valores = comparacion[metrica]
            if abs(valores['diferencia']) <= 0.005:
                continue
            cambios.append({
                'metrica': metrica, 'etiqueta': etiqueta, 'tipo': tipo,
                **valores,
                'variacion': round(valores['diferencia'] / abs(valores['anterior']) * 100, 2)
                    if abs(valores['anterior']) > 0.005 else None,
                'direccion': 'positiva' if valores['diferencia'] > 0 else 'negativa',
            })

        servicios_por_nombre = {}
        for servicio in servicios:
            servicios_por_nombre.setdefault(normalizar_nombre_variable(servicio['campania']), []).append(servicio)
        servicios_detalle = []
        for coincidentes in servicios_por_nombre.values():
            principal = dict(max(coincidentes, key=lambda item: abs(item['impacto_facturacion'])))
            principal['comparacion'] = dict(principal['comparacion'])
            for metrica in ('dotacion_requerida', 'horas_proyectadas'):
                fuente = max(
                    coincidentes,
                    key=lambda item: abs(item['comparacion'][metrica]['diferencia']),
                )
                principal['comparacion'][metrica] = fuente['comparacion'][metrica]
            fuente_precio = max(
                coincidentes,
                key=lambda item: abs(item['comparacion']['precio_final']['actual'])
                    + abs(item['comparacion']['precio_final']['anterior']),
            )
            principal['comparacion']['precio_final'] = fuente_precio['comparacion']['precio_final']
            principal['metricas_cambiadas'] = sorted({
                metrica
                for item in coincidentes
                for metrica in item.get('metricas_cambiadas', [cambio['metrica'] for cambio in item['cambios']])
            })
            servicios_detalle.append(principal)

        grupo.update({
            'site': ' / '.join(sorted(grupo.pop('sites'))),
            'servicios': sorted(servicios_detalle, key=lambda item: abs(item['impacto_facturacion']), reverse=True),
            'cantidad_servicios': len(servicios_detalle),
            'metricas_cambiadas': sorted(grupo['metricas_cambiadas']),
            'estado': estado, 'movimiento': 'variacion',
            'impacto_facturacion': round(impacto, 2),
            'facturacion_anterior': round(comparacion['total_proyectado']['anterior'], 2),
            'facturacion_actual': round(comparacion['total_proyectado']['actual'], 2),
            'comparacion': comparacion, 'cambios': cambios,
            'lectura': lectura,
            'detalle': ' '.join(item['detalle'] for item in servicios),
        })
        salida.append(grupo)
    return sorted(salida, key=lambda item: (item['mes'], -abs(item['impacto_facturacion']), item['cliente']))


def construir_notificaciones_proyecciones(year):
    meses = [item['value'] for item in opciones_meses_proyeccion(year)]
    meses_comparacion = set(meses)
    meses_comparacion.update(mes_anterior_proyeccion(mes) for mes in meses)
    snapshots = {}

    asociaciones = AsignacionComercial.query.filter_by(activa=True).all()
    sites_por_clave = {
        (normalizar_header(item.cliente), normalizar_nombre_variable(item.campania)):
            (item.gerente or item.jefe_site or 'Sin site')
        for item in asociaciones
    }

    def clave_registro(cliente, campania):
        return normalizar_header(cliente), normalizar_nombre_variable(campania)

    def obtener(cliente, campania, mes, site=''):
        clave = (*clave_registro(cliente, campania), mes)
        if clave not in snapshots:
            snapshots[clave] = {
                'site': site or sites_por_clave.get(clave[:2], 'Sin site'),
                'cliente': cliente or campania,
                'campania': campania or cliente,
                'mes': mes,
                'fuentes': set(),
                'tipo_plp': '',
                'tiene_nocturnidad': False,
                'porcentaje_nocturnidad': 0.0,
                **{metrica: 0.0 for metrica, _, _ in METRICAS_NOTIFICACIONES_PROYECCION},
            }
        elif site and snapshots[clave]['site'] in ('', 'Sin site'):
            snapshots[clave]['site'] = site
        return snapshots[clave]

    proyecciones = ProyeccionMatriz.query.filter(ProyeccionMatriz.mes.in_(meses_comparacion)).all()
    for registro in proyecciones:
        es_personal = normalizar_header(registro.cliente).startswith('personal')
        if es_personal and not str(registro.tipo_plp or '').strip():
            continue
        item = obtener(registro.cliente, registro.campania, registro.mes)
        item['fuentes'].add('proyeccion')
        item['tipo_plp'] = str(registro.tipo_plp or '').strip()
        item['tiene_nocturnidad'] = bool(registro.tiene_nocturnidad)
        item['porcentaje_nocturnidad'] = numero_seguro(registro.porcentaje_nocturnidad)
        item['dotacion_requerida'] += numero_seguro(registro.dotacion_requerida)
        item['horas_proyectadas'] += numero_seguro(registro.horas_proyectadas)

    precios = ProyeccionPrecio.query.filter(ProyeccionPrecio.mes.in_(meses_comparacion)).all()
    precios_por_referencia = {}
    for registro in precios:
        precios_por_referencia[(normalizar_nombre_variable(registro.campania), registro.mes)] = registro
        item = obtener(registro.cliente, registro.campania, registro.mes, registro.site or '')
        item['fuentes'].add('precio')
        item['precio_base'] = numero_seguro(registro.precio_base)
        item['alcance'] = numero_seguro(registro.alcance_porcentaje)
        item['precio_final'] = numero_seguro(registro.precio_final)
        item['importe_fijo'] = numero_seguro(registro.importe_fijo_mensual)

    variables = VariableCampania.query.filter(VariableCampania.mes.in_(meses_comparacion)).all()
    variables_por_referencia = {}
    for registro in variables:
        variables_por_referencia[(normalizar_nombre_variable(registro.campania), registro.mes)] = registro
        item = obtener(registro.cliente, registro.campania, registro.mes, registro.site or '')
        item['fuentes'].add('variable')
        item['variable_porcentaje'] = numero_seguro(registro.porcentaje)

    tarifaciones = TarifacionCampania.query.filter(TarifacionCampania.mes.in_(meses_comparacion)).all()
    for registro in tarifaciones:
        item = obtener(registro.cliente, registro.campania, registro.mes, registro.site or '')
        item['fuentes'].add('tarifacion')
        item['tarifacion'] += numero_seguro(registro.monto)

    for item in snapshots.values():
        if item['tipo_plp']:
            clave_diurna = (normalizar_nombre_variable(item['tipo_plp']), item['mes'])
            clave_nocturna = (normalizar_nombre_variable(f"{item['tipo_plp']} nocturnidad"), item['mes'])
            precio_diurno = precios_por_referencia.get(clave_diurna)
            precio_nocturno = precios_por_referencia.get(clave_nocturna) or precio_diurno
            porcentaje_nocturno = (
                max(0, min(100, item['porcentaje_nocturnidad'])) / 100
                if item['tiene_nocturnidad'] else 0
            )
            if precio_diurno:
                item['precio_base'] = (
                    numero_seguro(precio_diurno.precio_base) * (1 - porcentaje_nocturno)
                    + numero_seguro(precio_nocturno.precio_base) * porcentaje_nocturno
                )
                item['precio_final'] = (
                    numero_seguro(precio_diurno.precio_final) * (1 - porcentaje_nocturno)
                    + numero_seguro(precio_nocturno.precio_final) * porcentaje_nocturno
                )
                item['alcance'] = numero_seguro(precio_diurno.alcance_porcentaje)
                item['fuentes'].add('precio_bloque')
            variable = variables_por_referencia.get(clave_diurna)
            if variable:
                item['variable_porcentaje'] = numero_seguro(variable.porcentaje)
                item['fuentes'].add('variable_bloque')

        # En Personal, los precios por bloque ya fueron distribuidos entre sus
        # servicios. La fila del bloque conserva únicamente importes fijos o
        # tarifaciones para no duplicar horas, dotación ni cambios de tarifa.
        if (
            normalizar_header(item['cliente']).startswith('personal')
            and 'proyeccion' not in item['fuentes']
        ):
            item['precio_base'] = 0
            item['precio_final'] = 0
            item['alcance'] = 0
            item['variable_porcentaje'] = 0

        item['facturacion_horas'] = item['horas_proyectadas'] * item['precio_final']
        item['variable_importe'] = item['facturacion_horas'] * item['variable_porcentaje'] / 100
        item['total_proyectado'] = (
            item['facturacion_horas'] + item['importe_fijo']
            + item['variable_importe'] + item['tarifacion']
        )

    metadata = {clave: (etiqueta, tipo) for clave, etiqueta, tipo in METRICAS_NOTIFICACIONES_PROYECCION}
    notificaciones = []
    for mes in meses:
        anterior = mes_anterior_proyeccion(mes)
        claves_actuales = {clave[:2] for clave in snapshots if clave[2] == mes}
        claves_anteriores = {clave[:2] for clave in snapshots if clave[2] == anterior}
        if not claves_anteriores:
            continue
        for clave in sorted(claves_actuales | claves_anteriores):
            actual = snapshots.get((*clave, mes))
            previo = snapshots.get((*clave, anterior))
            referencia = actual or previo
            valores_actuales = dict(actual) if actual else {metrica: 0 for metrica in metadata}
            valores_previos = dict(previo) if previo else {metrica: 0 for metrica in metadata}

            # Neutraliza el efecto de la distinta cantidad de días hábiles. Las
            # horas actuales comparables mantienen las horas por persona del mes
            # anterior y solo aplican el cambio de dotación. Así, una campaña con
            # igual dotación y precio no genera una alerta por calendario.
            if actual and previo:
                dotacion_anterior = numero_seguro(valores_previos.get('dotacion_requerida'))
                dotacion_actual = numero_seguro(valores_actuales.get('dotacion_requerida'))
                horas_anteriores = numero_seguro(valores_previos.get('horas_proyectadas'))
                if abs(dotacion_anterior) > 0.0001:
                    valores_actuales['horas_proyectadas'] = horas_anteriores * dotacion_actual / dotacion_anterior
                elif abs(dotacion_actual) <= 0.0001:
                    valores_actuales['horas_proyectadas'] = 0
                valores_actuales['facturacion_horas'] = (
                    numero_seguro(valores_actuales.get('horas_proyectadas'))
                    * numero_seguro(valores_actuales.get('precio_final'))
                )
                valores_actuales['variable_importe'] = (
                    valores_actuales['facturacion_horas']
                    * numero_seguro(valores_actuales.get('variable_porcentaje')) / 100
                )
                valores_actuales['total_proyectado'] = (
                    valores_actuales['facturacion_horas']
                    + numero_seguro(valores_actuales.get('importe_fijo'))
                    + valores_actuales['variable_importe']
                    + numero_seguro(valores_actuales.get('tarifacion'))
                )
            cambios = []
            for metrica, etiqueta, tipo in METRICAS_NOTIFICACIONES_PROYECCION:
                valor_anterior = numero_seguro(valores_previos.get(metrica))
                valor_actual = numero_seguro(valores_actuales.get(metrica))
                diferencia = valor_actual - valor_anterior
                tolerancia = 0.0001 if tipo == 'porcentaje' else 0.005
                if abs(diferencia) <= tolerancia:
                    continue
                variacion = (diferencia / abs(valor_anterior) * 100) if abs(valor_anterior) > tolerancia else None
                cambios.append({
                    'metrica': metrica,
                    'etiqueta': etiqueta,
                    'tipo': tipo,
                    'anterior': round(valor_anterior, 4),
                    'actual': round(valor_actual, 4),
                    'diferencia': round(diferencia, 4),
                    'variacion': round(variacion, 2) if variacion is not None else None,
                    'direccion': 'positiva' if diferencia > 0 else 'negativa',
                })
            if not cambios:
                continue

            impacto = numero_seguro(valores_actuales.get('total_proyectado')) - numero_seguro(valores_previos.get('total_proyectado'))
            direcciones = {cambio['direccion'] for cambio in cambios}
            if abs(impacto) > 0.005:
                estado = 'positiva' if impacto > 0 else 'negativa'
            elif len(direcciones) > 1:
                estado = 'mixta'
            else:
                estado = next(iter(direcciones))
            if previo is None:
                movimiento = 'alta'
            elif actual is None:
                movimiento = 'baja'
            else:
                movimiento = 'variacion'

            comparacion = {}
            for metrica in ('dotacion_requerida', 'horas_proyectadas', 'precio_final', 'total_proyectado'):
                valor_anterior = numero_seguro(valores_previos.get(metrica))
                valor_actual = numero_seguro(valores_actuales.get(metrica))
                comparacion[metrica] = {
                    'anterior': round(valor_anterior, 4),
                    'actual': round(valor_actual, 4),
                    'diferencia': round(valor_actual - valor_anterior, 4),
                }

            detalle_partes = []
            prioritarias = sorted(
                cambios,
                key=lambda cambio: (
                    0 if cambio['metrica'] == 'total_proyectado' else
                    1 if cambio['metrica'] in ('horas_proyectadas', 'precio_final') else 2,
                    -abs(cambio['diferencia']),
                ),
            )
            for cambio in prioritarias:
                verbo = 'aumentó' if cambio['diferencia'] > 0 else 'disminuyó'
                detalle_partes.append(
                    f"{cambio['etiqueta']} {verbo} de "
                    f"{formato_cambio_proyeccion(cambio['anterior'], cambio['tipo'])} a "
                    f"{formato_cambio_proyeccion(cambio['actual'], cambio['tipo'])} "
                    f"({formato_cambio_proyeccion(cambio['diferencia'], cambio['tipo'])})."
                )
            metricas_relevantes = {
                'dotacion_requerida', 'horas_proyectadas', 'precio_final',
                'facturacion_horas', 'importe_fijo', 'variable_importe',
                'tarifacion', 'total_proyectado',
            }
            if not any(cambio['metrica'] in metricas_relevantes for cambio in cambios):
                continue
            notificaciones.append({
                'id': f'{mes}|{clave[0]}|{clave[1]}',
                'mes': mes,
                'mes_label': etiqueta_mes_proyeccion(mes),
                'mes_anterior': anterior,
                'mes_anterior_label': etiqueta_mes_proyeccion(anterior),
                'site': referencia.get('site') or 'Sin site',
                'cliente': referencia.get('cliente') or '',
                'campania': referencia.get('campania') or '',
                'estado': estado,
                'movimiento': movimiento,
                'impacto_facturacion': round(impacto, 2),
                'facturacion_anterior': round(numero_seguro(valores_previos.get('total_proyectado')), 2),
                'facturacion_actual': round(numero_seguro(valores_actuales.get('total_proyectado')), 2),
                'comparacion': comparacion,
                'lectura': lectura_cambio_proyeccion(movimiento, impacto, comparacion),
                'cambios': cambios,
                'detalle': ' '.join(detalle_partes),
            })

    notificaciones = consolidar_notificaciones_por_cliente(notificaciones)
    return {
        'success': True,
        'year': year,
        'meses': opciones_meses_proyeccion(year),
        'metricas': [
            {'value': clave, 'label': etiqueta, 'tipo': tipo}
            for clave, etiqueta, tipo in METRICAS_NOTIFICACIONES_PROYECCION
        ],
        'criterio': 'Comparación normalizada con las horas por persona del mes anterior; excluye el efecto de los días laborables.',
        'notificaciones': notificaciones,
    }


def direccion_importe_notificacion(impacto):
    importe = numero_seguro(impacto)
    return 'sube' if importe > 0.005 else 'baja' if importe < -0.005 else 'sin_impacto'


def filtrar_notificaciones_proyecciones(items, argumentos):
    def seleccion(nombre):
        valores = argumentos.getlist(nombre) if hasattr(argumentos, 'getlist') else [argumentos.get(nombre)]
        return {str(valor).strip() for valor in valores if valor and str(valor).strip()}
    mes = seleccion('mes')
    estado = seleccion('estado')
    direccion_importe = seleccion('direccion_importe')
    metrica = seleccion('metrica')
    busqueda = normalizar_header(argumentos.get('buscar') or '')
    return [item for item in items if (
        (not mes or item['mes'] in mes)
        and (not estado or item['estado'] in estado)
        and (not direccion_importe or direccion_importe_notificacion(item['impacto_facturacion']) in direccion_importe)
        and (not metrica or metrica.intersection(item.get('metricas_cambiadas', [])))
        and (not busqueda or busqueda in normalizar_header(
            f"{item['site']} {item['cliente']} {item['campania']} {item['detalle']}"
        ))
    )]


@main_bp.route('/api/notificaciones-proyecciones', methods=['GET'])
@login_requerido
def api_notificaciones_proyecciones():
    year = int(request.args.get('year') or anio_operativo())
    data = construir_notificaciones_proyecciones(year)
    data['notificaciones'] = filtrar_notificaciones_proyecciones(data['notificaciones'], request.args)
    return jsonify(data)


@main_bp.route('/api/notificaciones-proyecciones/exportar', methods=['GET'])
@login_requerido
def exportar_notificaciones_proyecciones():
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    year = int(request.args.get('year') or anio_operativo())
    data = construir_notificaciones_proyecciones(year)
    items = filtrar_notificaciones_proyecciones(data['notificaciones'], request.args)
    wb = Workbook()
    ws = wb.active
    ws.title = 'REPORTE'
    ws.append([
        'Mes', 'Comparado con', 'Campaña / bloque', 'Site', 'Cliente',
        'Cambio de dotación', 'Cambio de horas comparables', 'Cambio de precio promedio ponderado',
        'Impacto neto comparable $', 'Lectura', 'Detalle completo',
    ])

    def texto_comparacion(item, metrica, tipo):
        valores = item['comparacion'][metrica]
        if abs(valores['diferencia']) <= 0.005:
            return f"Sin cambio: {formato_cambio_proyeccion(valores['actual'], tipo)}"
        return (
            f"{formato_cambio_proyeccion(valores['anterior'], tipo)} → "
            f"{formato_cambio_proyeccion(valores['actual'], tipo)} "
            f"({formato_cambio_proyeccion(valores['diferencia'], tipo)})"
        )

    for item in items:
        ws.append([
            item['mes_label'], item['mes_anterior_label'], item['campania'], item['site'], item['cliente'],
            texto_comparacion(item, 'dotacion_requerida', 'numero'),
            texto_comparacion(item, 'horas_proyectadas', 'numero'),
            texto_comparacion(item, 'precio_final', 'moneda'),
            item['impacto_facturacion'], item['lectura'].replace('Suba real', 'Suba comparable').replace('Baja real', 'Baja comparable'), item['detalle'],
        ])

    detalle_ws = wb.create_sheet('DETALLE')
    headers = [
        'Mes', 'Comparado con', 'Dirección del importe', 'Movimiento', 'Site', 'Cliente', 'Campaña',
        'Importe comparable anterior', 'Importe comparable actual', 'Impacto comparable',
        'Métrica', 'Valor anterior', 'Valor actual', 'Diferencia', 'Variación %', 'Detalle',
    ]
    detalle_ws.append(headers)
    for item in items:
        for servicio in item['servicios']:
            for cambio in servicio['cambios']:
                detalle_ws.append([
                    item['mes_label'], item['mes_anterior_label'], {
                        'sube': 'Subió el importe', 'baja': 'Bajó el importe', 'sin_impacto': 'Sin impacto neto relevante'
                    }[direccion_importe_notificacion(servicio['impacto_facturacion'])],
                    servicio['movimiento'].capitalize(), servicio['site'], item['cliente'], servicio['campania'],
                    servicio['facturacion_anterior'], servicio['facturacion_actual'], servicio['impacto_facturacion'],
                    cambio['etiqueta'], cambio['anterior'], cambio['actual'], cambio['diferencia'],
                    cambio['variacion'], servicio['detalle'],
                ])
    azul = PatternFill('solid', fgColor='1E3A5F')
    verde = PatternFill('solid', fgColor='DCFCE7')
    rojo = PatternFill('solid', fgColor='FFE4E6')
    for hoja in (ws, detalle_ws):
        for celda in hoja[1]:
            celda.fill = azul
            celda.font = Font(bold=True, color='FFFFFF')
            celda.alignment = Alignment(horizontal='center')
        hoja.freeze_panes = 'A2'
        hoja.auto_filter.ref = hoja.dimensions

    for fila in range(2, ws.max_row + 1):
        ws.cell(fila, 9).number_format = '$ #,##0.00;[Red]-$ #,##0.00'
        ws.cell(fila, 9).fill = verde if numero_seguro(ws.cell(fila, 9).value) >= 0 else rojo
        for columna in (6, 7, 8, 10, 11):
            ws.cell(fila, columna).alignment = Alignment(wrap_text=True, vertical='top')
    for indice, ancho in enumerate([15, 15, 30, 20, 22, 25, 25, 28, 20, 48, 90], 1):
        ws.column_dimensions[get_column_letter(indice)].width = ancho

    for fila in range(2, detalle_ws.max_row + 1):
        for columna in (8, 9, 10):
            detalle_ws.cell(fila, columna).number_format = '$ #,##0.00;[Red]-$ #,##0.00'
        detalle_ws.cell(fila, 15).number_format = '0.00%'
        if detalle_ws.cell(fila, 15).value is not None:
            detalle_ws.cell(fila, 15).value = detalle_ws.cell(fila, 15).value / 100
        detalle_ws.cell(fila, 16).alignment = Alignment(wrap_text=True, vertical='top')
    anchos = [16, 16, 12, 12, 20, 22, 30, 20, 20, 20, 24, 18, 18, 18, 14, 80]
    for indice, ancho in enumerate(anchos, 1):
        detalle_ws.column_dimensions[get_column_letter(indice)].width = ancho
    criterio_ws = wb.create_sheet('COMO LEER')
    criterio_ws.append(['Criterio', data['criterio']])
    criterio_ws.append(['Comparación', 'Cada mes se compara con su mes anterior. No es un historial de ediciones.'])
    criterio_ws.append(['Dirección', 'Subió y bajó describen el importe comparable; no califican si el cambio es bueno o malo.'])
    criterio_ws.append(['Servicios', 'Un cliente puede tener servicios con subas y bajas que se compensen en el neto.'])
    criterio_ws.column_dimensions['A'].width = 20
    criterio_ws.column_dimensions['B'].width = 110
    for fila_criterio in criterio_ws:
        fila_criterio[1].alignment = Alignment(wrap_text=True, vertical='top')
    salida = BytesIO()
    wb.save(salida)
    salida.seek(0)
    return send_file(
        salida,
        as_attachment=True,
        download_name=f'Notificaciones_proyecciones_{year}.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@main_bp.route('/api/control-proyecciones', methods=['GET'])
@login_requerido
def api_control_proyecciones():
    year = int(request.args.get('year') or anio_operativo())
    meses_info = opciones_meses_proyeccion(year)
    data = construir_control_proyecciones_data(year)
    data.update({
        'success': True,
        'year': year,
        'meses': meses_info,
    })
    return jsonify(data)


def cargar_base_directorio(nombre):
    ruta = os.path.join(current_app.root_path, 'data', nombre)
    with open(ruta, encoding='utf-8') as archivo:
        return json.load(archivo)


def asegurar_graficos_dotaciones_iniciales():
    if GraficoDotacionMensual.query.first():
        return
    for year_texto, series in cargar_base_directorio('dotaciones_resumen_historico.json')['graficos'].items():
        year = int(year_texto)
        for indice, requerida in enumerate(series['requerida'], 1):
            db.session.add(GraficoDotacionMensual(
                fecha=date(year, indice, 1), dotacion_requerida=requerida,
                activa_sl=series['sl'][indice - 1], activa_ba=series['ba'][indice - 1],
            ))
    db.session.commit()


def asegurar_dotaciones_iniciales():
    if DotacionMensual.query.first():
        return
    for mes, requerida, personal in cargar_base_directorio('dotaciones_resumen_historico.json')['indicadores']:
        db.session.add(DotacionMensual(
            fecha=datetime.strptime(f'{mes}-01', '%Y-%m-%d').date(),
            dotacion_requerida=requerida,
            personal=personal,
        ))
    db.session.commit()


def asegurar_dotaciones_clientes_iniciales():
    ruta = os.path.join(current_app.root_path, 'dotaciones_clientes_iniciales.json')
    if not os.path.exists(ruta):
        return
    with open(ruta, encoding='utf-8') as archivo:
        registros = json.load(archivo)
    if DotacionClienteMensual.query.count() >= len(registros):
        return
    for cliente, mes, valor in registros:
        fecha = datetime.strptime(f'{mes}-01', '%Y-%m-%d').date()
        if not DotacionClienteMensual.query.filter_by(cliente=cliente, fecha=fecha).first():
            db.session.add(DotacionClienteMensual(cliente=cliente, fecha=fecha, dotacion=valor))
    db.session.commit()


def construir_dotaciones_clientes_data(year=None):
    asegurar_dotaciones_clientes_iniciales()
    registros = DotacionClienteMensual.query.order_by(DotacionClienteMensual.fecha, DotacionClienteMensual.cliente).all()
    anios = sorted({item.fecha.year for item in registros})
    year = year if year in anios else (anios[-1] if anios else anio_operativo())
    fechas_todas = sorted({item.fecha for item in registros})
    fechas = [fecha for fecha in fechas_todas if fecha.year == year]
    meses = [fecha.strftime('%Y-%m') for fecha in fechas]
    ultimo = fechas[-1] if fechas else None
    diciembre = next((fecha for fecha in reversed(fechas_todas) if fecha.month == 12 and fecha < ultimo), None) if ultimo else None
    por_cliente = {}
    for item in registros:
        por_cliente.setdefault(item.cliente, {})[item.fecha.strftime('%Y-%m')] = float(item.dotacion or 0)
    clientes = []
    mes_ultimo = ultimo.strftime('%Y-%m') if ultimo else None
    mes_diciembre = diciembre.strftime('%Y-%m') if diciembre else None
    for cliente, valores in sorted(por_cliente.items(), key=lambda item: (item[0] != 'Personal', item[0].lower())):
        valores_anio = [valor for mes, valor in valores.items() if mes.startswith(str(year))]
        clientes.append({
            'cliente': cliente,
            'meses': {mes: valor for mes, valor in valores.items() if mes.startswith(str(year))},
            'diferencia': round(valores.get(mes_ultimo, 0) - valores.get(mes_diciembre, 0), 2),
            'promedio': round(sum(valores_anio) / len(valores_anio), 2) if valores_anio else 0,
        })
    totales = {mes: round(sum(por_cliente[cliente].get(mes, 0) for cliente in por_cliente), 2) for mes in meses}
    if mes_diciembre:
        totales[mes_diciembre] = round(sum(valores.get(mes_diciembre, 0) for valores in por_cliente.values()), 2)
    personal_valores = por_cliente.get('Personal', {})
    personal = {mes: valor for mes, valor in personal_valores.items() if mes.startswith(str(year)) or mes == mes_diciembre}
    return {
        'year': year,
        'anios': anios,
        'meses': meses,
        'clientes': clientes,
        'totales': totales,
        'personal': personal,
        'ultimo_mes': mes_ultimo,
        'diciembre_base': mes_diciembre,
    }


@main_bp.route('/api/indicadores', methods=['GET'])
@login_requerido
def api_indicadores():
    asegurar_dotaciones_iniciales()
    registros = DotacionMensual.query.order_by(DotacionMensual.fecha).all()
    anios_dotacion = sorted({item.fecha.year for item in registros})
    try:
        year = int(request.args.get('year') or (anios_dotacion[-1] if anios_dotacion else anio_operativo()))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['El año no es válido']}), 400
    if not 2020 <= year <= 2100:
        return jsonify({'success': False, 'errores': ['El año debe estar entre 2020 y 2100']}), 400
    actuales = [item for item in registros if item.fecha.year == year]
    ultimo = actuales[-1] if actuales else None
    diciembre = next(
        (item for item in reversed(registros) if item.fecha.month == 12 and item.fecha.year < year),
        None,
    )

    def promedio(campo):
        valores = [float(getattr(item, campo) or 0) for item in actuales if float(getattr(item, campo) or 0) > 0]
        return round(sum(valores) / len(valores), 2) if valores else 0

    horas_por_mes, fuente, actualizado_en = horas_resumen_por_mes(year)
    meses_disponibles = sorted(horas_por_mes)
    desde_solicitado = str(request.args.get('desde') or '').strip()
    hasta_solicitado = str(request.args.get('hasta') or request.args.get('mes') or '').strip()
    mes_desde = desde_solicitado if desde_solicitado in meses_disponibles else (
        meses_disponibles[0] if meses_disponibles else None
    )
    mes_hasta = hasta_solicitado if hasta_solicitado in meses_disponibles else (
        meses_disponibles[-1] if meses_disponibles else None
    )
    if mes_desde and mes_hasta and mes_desde > mes_hasta:
        return jsonify({'success': False, 'errores': ['El mes Desde no puede ser posterior al mes Hasta']}), 400
    return jsonify({
        'success': True,
        'reloj': medicion_reloj(year, horas_por_mes, fuente, actualizado_en, mes_desde, mes_hasta),
        'dotaciones': {
            'serie': [item.to_dict() for item in registros],
            'ultimo': ultimo.to_dict() if ultimo else None,
            'diciembre_base': diciembre.to_dict() if diciembre else None,
            'diferencia_requerida': round(float(ultimo.dotacion_requerida) - float(diciembre.dotacion_requerida), 2) if ultimo and diciembre else 0,
            'diferencia_personal': round(float(ultimo.personal) - float(diciembre.personal), 2) if ultimo and diciembre else 0,
            'promedio_requerida': promedio('dotacion_requerida'),
            'promedio_personal': promedio('personal'),
        },
    })


@main_bp.route('/api/dotaciones', methods=['POST'])
@edicion_requerida
def api_guardar_dotacion():
    data = request.get_json(silent=True) or {}
    try:
        fecha = datetime.strptime(str(data.get('mes') or ''), '%Y-%m').date().replace(day=1)
        requerida = parse_numero(data.get('dotacion_requerida'))
        personal = parse_numero(data.get('personal'))
        if requerida <= 0 or personal <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['Mes, dotación requerida y personal deben ser valores válidos mayores que cero']}), 400
    registro = DotacionMensual.query.filter_by(fecha=fecha).first()
    antes = registro.to_dict() if registro else None
    if not registro:
        registro = DotacionMensual(fecha=fecha)
        db.session.add(registro)
    registro.dotacion_requerida = requerida
    registro.personal = personal
    db.session.flush()
    registrar_historial('edicion' if antes else 'creacion', 'dotaciones_mensuales', fecha.isoformat(),
                        f'Dotaciones guardadas: {fecha:%m/%Y}', antes=antes, despues=registro.to_dict())
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Mes guardado', 'registro': registro.to_dict()})


@main_bp.route('/api/dotaciones-clientes', methods=['GET'])
@login_requerido
def api_dotaciones_clientes():
    try:
        year = int(request.args.get('year')) if request.args.get('year') else None
    except ValueError:
        year = None
    return jsonify({'success': True, **construir_dotaciones_clientes_data(year)})


@main_bp.route('/api/graficos-evolutivo-dotaciones', methods=['GET'])
@login_requerido
def api_graficos_evolutivo_dotaciones():
    """Replica las fórmulas de la hoja: total por mes y fila Personal."""
    asegurar_dotaciones_clientes_iniciales()
    registros = DotacionClienteMensual.query.order_by(DotacionClienteMensual.fecha).all()
    por_mes = {}
    for registro in registros:
        if registro.fecha < date(2023, 1, 1):
            continue
        clave = registro.fecha.strftime('%Y-%m')
        item = por_mes.setdefault(clave, {
            'fecha': registro.fecha.isoformat(), 'dotacion_requerida': 0.0, 'personal': 0.0,
        })
        valor = float(registro.dotacion or 0)
        item['dotacion_requerida'] += valor
        if normalizar_header(registro.cliente) == 'personal':
            item['personal'] += valor
    serie = []
    for clave in sorted(por_mes):
        item = por_mes[clave]
        item['dotacion_requerida'] = round(item['dotacion_requerida'], 2)
        item['personal'] = round(item['personal'], 2)
        serie.append(item)
    return jsonify({'success': True, 'serie': serie, 'origen': 'dotaciones_clientes_mensuales'})


@main_bp.route('/api/dotaciones-clientes', methods=['POST'])
@edicion_requerida
def api_guardar_dotaciones_clientes():
    data = request.get_json(silent=True) or {}
    try:
        fecha = datetime.strptime(str(data.get('mes') or ''), '%Y-%m').date().replace(day=1)
    except ValueError:
        return jsonify({'success': False, 'errores': ['El mes no es válido']}), 400
    filas = data.get('clientes') or []
    errores = []
    normalizadas = []
    vistos = set()
    for index, fila in enumerate(filas, 1):
        cliente = str(fila.get('cliente') or '').strip()
        try:
            valor = parse_numero(fila.get('dotacion'))
        except ValueError:
            errores.append(f'La dotación de la fila {index} no es válida')
            continue
        clave = normalizar_header(cliente)
        if not cliente:
            errores.append(f'El cliente de la fila {index} es obligatorio')
        elif clave in vistos:
            errores.append(f'El cliente {cliente} está repetido')
        elif valor < 0:
            errores.append(f'La dotación de {cliente} no puede ser negativa')
        else:
            vistos.add(clave)
            normalizadas.append((cliente, valor))
    if errores or not normalizadas:
        return jsonify({'success': False, 'errores': errores or ['Debe cargar al menos un cliente']}), 400
    antes = [item.to_dict() for item in DotacionClienteMensual.query.filter_by(fecha=fecha).all()]
    for cliente, valor in normalizadas:
        registro = DotacionClienteMensual.query.filter_by(cliente=cliente, fecha=fecha).first()
        if not registro:
            registro = DotacionClienteMensual(cliente=cliente, fecha=fecha)
            db.session.add(registro)
        registro.dotacion = valor
    db.session.flush()
    despues = [item.to_dict() for item in DotacionClienteMensual.query.filter_by(fecha=fecha).all()]
    registrar_historial('edicion' if antes else 'creacion', 'dotaciones_clientes_mensuales', fecha.isoformat(),
                        f'Dotaciones por cliente guardadas: {fecha:%m/%Y}', antes={'filas': antes}, despues={'filas': despues})
    db.session.commit()
    return jsonify({'success': True, 'mensaje': f'{len(normalizadas)} clientes guardados para {fecha:%m/%Y}'})


@main_bp.route('/api/graficos-dotaciones', methods=['GET'])
@login_requerido
def api_graficos_dotaciones():
    asegurar_graficos_dotaciones_iniciales()
    registros = GraficoDotacionMensual.query.order_by(GraficoDotacionMensual.fecha).all()
    return jsonify({'success': True, 'serie': [item.to_dict() for item in registros]})


@main_bp.route('/api/graficos-dotaciones', methods=['POST'])
@edicion_requerida
def api_guardar_grafico_dotacion():
    data = request.get_json(silent=True) or {}
    try:
        fecha = datetime.strptime(str(data.get('mes') or ''), '%Y-%m').date().replace(day=1)
        requerida = parse_numero(data.get('dotacion_requerida'))
        activa_sl = parse_numero(data.get('activa_sl'))
        activa_ba = parse_numero(data.get('activa_ba'))
        if min(requerida, activa_sl, activa_ba) < 0 or requerida == 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['Mes y dotaciones deben ser valores válidos; la requerida debe ser mayor que cero']}), 400
    registro = GraficoDotacionMensual.query.filter_by(fecha=fecha).first()
    antes = registro.to_dict() if registro else None
    if not registro:
        registro = GraficoDotacionMensual(fecha=fecha)
        db.session.add(registro)
    registro.dotacion_requerida = requerida
    registro.activa_sl = activa_sl
    registro.activa_ba = activa_ba
    db.session.flush()
    despues = registro.to_dict()
    registrar_historial('edicion' if antes else 'creacion', 'graficos_dotaciones_mensuales', fecha.isoformat(),
                        f'Gráfico de dotaciones guardado: {fecha:%m/%Y}',
                        antes={'filas': [antes] if antes else []}, despues={'filas': [despues]})
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Mes guardado', 'registro': despues})


def cliente_variacion_horas(nombre, campania=None):
    """Agrupa las aperturas operativas como la hoja Variación horas ctes."""
    normalizado = normalizar_header(nombre)
    campania_normalizada = normalizar_header(campania)
    if normalizado == 'supervielle' and 'seguro' in campania_normalizada:
        return 'Supervielle Seguros'
    if normalizado.startswith('personal'):
        return 'Personal'
    if normalizado.startswith('santander'):
        return 'Santander'
    if normalizado.startswith('naturgy'):
        return 'Naturgy'
    if normalizado.startswith('bbva'):
        return 'BBVA'
    if normalizado.startswith('mirgor'):
        return 'Mirgor'
    if normalizado.startswith('unicef'):
        return 'Unicef'
    if normalizado in ('river', 'river plate'):
        return 'River Plate'
    if normalizado in ('carrefour', 'bsf carrefour'):
        return 'Bsf Carrefour'
    if normalizado in ('galicia', 'galicia seguros'):
        return 'Galicia'
    nombres = {
        'metrogas': 'Metrogas', 'omint': 'Omint', 'supervielle seguros': 'Supervielle Seguros',
        'assurant': 'Assurant', 'qualia': 'Qualia', 'leiva joyas': 'Leiva Joyas',
        'banco piano': 'Banco Piano', 'openpay': 'Openpay', 'gire': 'Gire',
        'supervielle': 'Supervielle', 'spazios': 'Spazios', 'farmapay': 'Farmapay',
        'bice': 'Bice', 'yamaha': 'Yamaha', 'bibank': 'BiBank', 'bi bank': 'BiBank',
        'johnson & johnson': 'Johnson & Johnson', 'cachamai': 'Cachamai',
        'banco comafi': 'Banco Comafi', 'bna': 'BNA', 'autotekne': 'Autotekne',
        'invertir online': 'Invertir Online', 'shipnow': 'Shipnow',
    }
    return nombres.get(normalizado, str(nombre or '').strip())


def base_horas_clientes(anio):
    filas = facturacion_por_anio(Facturacion2026.query.with_entities(
        Facturacion2026.cliente, func.sum(Facturacion2026.horas_facturadas)
    ), anio).group_by(Facturacion2026.cliente).all()
    if filas:
        resultado = {}
        for cliente, horas in filas:
            clave = cliente_variacion_horas(cliente)
            resultado[clave] = resultado.get(clave, 0) + float(horas or 0)
        return resultado
    resultado = {}
    for registro in HistoricoClienteMensual.query.filter_by(year=anio).all():
        clave = cliente_variacion_horas(registro.cliente)
        resultado[clave] = resultado.get(clave, 0) + float(registro.base_dict().get('horas_realizadas') or 0)
    return resultado


@main_bp.route('/api/variacion-horas-clientes', methods=['GET'])
@login_requerido
def api_variacion_horas_clientes():
    year = int(request.args.get('year') or anio_operativo())
    anterior = year - 1
    meses = [item['value'] for item in opciones_meses_proyeccion(year)]
    reales_por_mes = dict(facturacion_por_anio(Facturacion2026.query.with_entities(
        Facturacion2026.mes, func.sum(Facturacion2026.horas_facturadas)
    ), year).group_by(Facturacion2026.mes).all())
    corte = max((mes for mes in meses if mes in reales_por_mes), default=None)

    reales = {}
    filas_reales = facturacion_por_anio(Facturacion2026.query.with_entities(
        Facturacion2026.cliente, func.sum(Facturacion2026.horas_facturadas)
    ), year).group_by(Facturacion2026.cliente).all()
    for cliente, horas in filas_reales:
        clave = cliente_variacion_horas(cliente)
        reales[clave] = reales.get(clave, 0) + float(horas or 0)

    meses_proyectados = [mes for mes in meses if not corte or mes > corte]
    proyectadas = {}
    filas_proyectadas = ProyeccionMatriz.query.with_entities(
        ProyeccionMatriz.cliente, ProyeccionMatriz.campania,
        func.sum(ProyeccionMatriz.horas_requeridas * ProyeccionMatriz.porcentaje_cumplimiento / 100),
    ).filter(
        ProyeccionMatriz.mes.in_(meses_proyectados),
        or_(ProyeccionMatriz.tipo_plp.is_(None), ProyeccionMatriz.tipo_plp == ''),
    ).group_by(ProyeccionMatriz.cliente, ProyeccionMatriz.campania).all()
    for cliente, campania, horas in filas_proyectadas:
        clave = cliente_variacion_horas(cliente, campania)
        proyectadas[clave] = proyectadas.get(clave, 0) + float(horas or 0)

    base = base_horas_clientes(anterior)
    orden = list(base)
    for cliente in list(reales) + list(proyectadas):
        if cliente and cliente not in orden:
            orden.append(cliente)
    filas = []
    for cliente in orden:
        hs_anterior = float(base.get(cliente) or 0)
        real = float(reales.get(cliente) or 0)
        proyeccion = float(proyectadas.get(cliente) or 0)
        mixto = real + proyeccion
        # La hoja de Excel omite las cuentas Next Gen sin horas. Se conservan
        # los clientes históricos que caen a cero, pero no filas 0 / 0 / 0.
        if abs(hs_anterior) <= .01 and abs(real) <= .01 and abs(proyeccion) <= .01:
            continue
        diferencia = mixto - hs_anterior
        control = float(proyectadas.get(cliente) or 0)
        filas.append({
            'cliente': cliente, 'anterior': round(hs_anterior, 2), 'real': round(real, 2),
            'proyectado': round(proyeccion, 2), 'mixto': round(mixto, 2),
            'diferencia': round(diferencia, 2),
            'variacion': round(diferencia / hs_anterior, 6) if hs_anterior else None,
            'control': round(control, 2), 'desvio_control': round(control - proyeccion, 2),
        })

    def totales(campo):
        return round(sum(float(fila.get(campo) or 0) for fila in filas), 2)
    total = {campo: totales(campo) for campo in ('anterior', 'real', 'proyectado', 'mixto', 'diferencia', 'control', 'desvio_control')}
    total['variacion'] = round(total['diferencia'] / total['anterior'], 6) if total['anterior'] else None
    control_real_fuente = round(sum(float(valor or 0) for valor in reales_por_mes.values()), 2)
    control_proyectado_fuente = round(sum(float(valor or 0) for _, _, valor in filas_proyectadas), 2)
    controles = {
        'real': {'tabla': total['real'], 'fuente': control_real_fuente, 'diferencia': round(total['real'] - control_real_fuente, 2)},
        'proyectado': {'tabla': total['proyectado'], 'fuente': control_proyectado_fuente, 'diferencia': round(total['proyectado'] - control_proyectado_fuente, 2)},
        'filas_descuadradas': sum(1 for fila in filas if abs(fila['desvio_control']) > .01),
    }
    return jsonify({'success': True, 'year': year, 'anterior': anterior, 'corte': corte,
                    'meses_proyectados': meses_proyectados, 'filas': filas, 'total': total, 'controles': controles})


DASHBOARD_COLUMNAS = [
    'gerente', 'jefe_site', 'conversion_dias', 'cliente_normalizado', 'mes', 'cliente', 'campania',
    'horas_objetivo', 'horas_cumplidas', 'diferencia_horas', 'cumplimiento_horas',
    'abs_sin_vacaciones', 'abs_total', 'ausentismo_total', 'abs_varias', 'ausencias_varias',
    'agentes_e_mas', 'agentes_lcon', 'agentes_ce', 'agentes_off', 'abs_tecnologico',
    'falta_insumos', 'sin_luz', 'sin_internet', 'abs_vacaciones', 'con_vacaciones',
    'logueados', 'agentes_ff', 'facturables_capa', 'facturables_total', 'facturables_os',
    'facturables_tt', 'dotacion_promedio', 'agentes_requeridos', 'agentes_requeridos_ss',
    'agentes_activos', 'over_requerido', 'activos_menos_requeridos', 'rotacion', 'agentes_baja',
    'separador_ap', 'separador_aq', 'aux_activos_horas', 'aux_ausencias_horas',
    'aux_insumos_horas', 'aux_luz_horas', 'aux_internet_horas', 'separador_aw',
    'separador_ax', 'aux_dotacion_promedio', 'aux_agentes_baja', 'separador_ba',
    'aux_agentes_activos', 'aux_ausencias',
]


def valor_dashboard_json(valor):
    if valor is None:
        return None
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, (int, float, str, bool)):
        return valor
    return str(valor)


@main_bp.route('/api/dashboard-operativo/plantilla', methods=['GET'])
@login_requerido
def descargar_plantilla_dashboard_operativo():
    """Genera la plantilla con la misma posición de columnas que la hoja Dashboard."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    encabezados = [
        '', 'Gte', 'Gte', 'Conversion Diras', '', 'Mes', 'Cliente', 'Campaña',
        'Horas objetivo', 'Hs cumplidas a facturar', 'Dif Hs', 'Cumplimiento Hs',
        '%ABS Sin Vacaciones', '%ABS Total', 'Ausentismo Total', '%ABS Varias',
        'Ausencias Varias', 'Agentes E+', 'Agentes LCON', 'Agentes CE', 'Agentes OFF',
        '%ABS Tecnológico', 'Agentes falta de insumos', 'Agentes Sin Luz',
        'Agentes Sin Internet', '%ABS Vacaciones', 'Agentes con Vacaciones',
        'Agentes Logueados', 'Agentes FF', 'Agentes Facturables en Capa',
        'Total Agentes Facturables', 'Agentes Facturables OS', 'Agentes Facturables TT',
        'Dotación Promedio', 'Agentes Requeridos', 'Agentes Requeridos SS',
        'Agentes Activos', '%Over Sobre Requerido', 'Activos - Requeridos SS',
        '%Rotación', 'Agentes Baja', '', '', 'Agentes Activos', 'Ausencias Varias',
        'Agentes falta de insumos', 'Agentes Sin Luz', 'Agentes Sin Internet', '', '',
        'Dotación Promedio', 'Agentes Baja', '', 'Agentes Activos', 'Ausencias',
    ]
    libro = Workbook()
    hoja = libro.active
    hoja.title = 'Dashboard'
    hoja['B1'] = 'PLANTILLA DE IMPORTACIÓN - DASHBOARD OPERATIVO'
    hoja.merge_cells(start_row=1, start_column=2, end_row=1, end_column=len(encabezados))
    hoja['B1'].fill = PatternFill('solid', fgColor='1F4E78')
    hoja['B1'].font = Font(color='FFFFFF', bold=True, size=12)
    hoja['B1'].alignment = Alignment(horizontal='center')
    borde = Border(bottom=Side(style='thin', color='FFFFFF'))
    for columna, encabezado in enumerate(encabezados, 1):
        celda = hoja.cell(row=2, column=columna, value=encabezado)
        celda.fill = PatternFill('solid', fgColor='203864')
        celda.font = Font(color='FFFFFF', bold=True)
        celda.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        celda.border = borde
        hoja.column_dimensions[get_column_letter(columna)].width = 18
    hoja.column_dimensions['A'].width = 3
    hoja.column_dimensions['F'].width = 13
    hoja.column_dimensions['G'].width = 28
    hoja.column_dimensions['H'].width = 32
    hoja.freeze_panes = 'I3'
    hoja.auto_filter.ref = f'B2:{get_column_letter(len(encabezados))}2'
    hoja.row_dimensions[1].height = 24
    hoja.row_dimensions[2].height = 42
    hoja.sheet_view.showGridLines = False
    for fila in range(3, 1003):
        hoja.cell(fila, 44, f'=SUMIF($I$2:$AO$2,AR$2,$I{fila}:$AO{fila})*6')
        hoja.cell(fila, 45, f'=SUMIF($I$2:$AO$2,AS$2,$I{fila}:$AO{fila})*6')
        hoja.cell(fila, 46, f'=SUMIF($I$2:$AO$2,AT$2,$I{fila}:$AO{fila})*6')
        hoja.cell(fila, 47, f'=SUMIF($I$2:$AO$2,AU$2,$I{fila}:$AO{fila})*6')
        hoja.cell(fila, 48, f'=SUMIF($I$2:$AO$2,AV$2,$I{fila}:$AO{fila})*6')
        hoja.cell(fila, 51, f'=SUMIF($I$2:$AO$2,AY$2,$I{fila}:$AO{fila})')
        hoja.cell(fila, 52, f'=SUMIF($I$2:$AO$2,AZ$2,$I{fila}:$AO{fila})')
        hoja.cell(fila, 54, f'=SUMIF($I$2:$AO$2,BB$2,$I{fila}:$AO{fila})')
        hoja.cell(fila, 55, f'=SUM(AS{fila}:AV{fila})/6')
    libro.calculation.fullCalcOnLoad = True
    libro.calculation.forceFullCalc = True
    salida = io.BytesIO()
    libro.save(salida)
    salida.seek(0)
    return send_file(salida, as_attachment=True,
                     download_name='Plantilla Dashboard operativo.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@main_bp.route('/api/dashboard-operativo', methods=['GET'])
@login_requerido
def api_dashboard_operativo():
    year = int(request.args.get('year') or anio_operativo())
    mes = [valor.strip() for valor in request.args.getlist('mes') if valor.strip()]
    query = DashboardOperativo.query.filter_by(year=year)
    if mes:
        query = query.filter(DashboardOperativo.mes.in_(mes))
    filas = query.order_by(DashboardOperativo.mes, DashboardOperativo.cliente, DashboardOperativo.campania).all()
    meses = sorted({fila.mes for fila in DashboardOperativo.query.filter_by(year=year).all()})
    datos = []
    for fila in filas:
        item = fila.to_dict()
        item['datos']['agentes_baja'] = fila.bajas_manual or 0
        def numero_aux(clave):
            try:
                return float(item['datos'].get(clave) or 0)
            except (TypeError, ValueError):
                return 0.0
        item['datos'].update({
            'aux_activos_horas': numero_aux('agentes_activos') * 6,
            'aux_ausencias_horas': numero_aux('ausencias_varias') * 6,
            'aux_insumos_horas': numero_aux('falta_insumos') * 6,
            'aux_luz_horas': numero_aux('sin_luz') * 6,
            'aux_internet_horas': numero_aux('sin_internet') * 6,
            'aux_dotacion_promedio': item['datos'].get('dotacion_promedio'),
            'aux_agentes_baja': fila.bajas_manual or 0,
            'aux_agentes_activos': item['datos'].get('agentes_activos'),
            'aux_ausencias': sum(numero_aux(clave) for clave in
                                 ('ausencias_varias', 'falta_insumos', 'sin_luz', 'sin_internet')),
        })
        datos.append(item)
    return jsonify({'success': True, 'year': year, 'meses': meses, 'columnas': DASHBOARD_COLUMNAS, 'filas': datos})


def importar_historico_desde_libro(libro):
    """Importa literalmente A:U de Historico, agrupado como sus SUMIFS."""
    nombre = next((n for n in libro.sheetnames if normalizar_header(n) == 'historico'), None)
    if not nombre:
        return 0
    grupos = {}
    campos = (
        ('horas_dotacion_activa', 8), ('horas_ausentismo', 9),
        ('dotacion_promedio', 10), ('bajas', 11), ('horas_requeridas', 12),
        ('horas_realizadas', 13), ('pagadas', 14), ('logueo', 15),
        ('dotacion_requerida', 20),
    )
    for row in libro[nombre].iter_rows(min_row=3, max_col=21, values_only=True):
        fecha, cliente = row[5], str(row[3] or '').strip()
        if not isinstance(fecha, (datetime, date)) or not cliente:
            continue
        mes = fecha.strftime('%Y-%m')
        clave = (mes, cliente)
        item = grupos.setdefault(clave, {
            'year': fecha.year, 'empresa': '', 'site': '', 'industria': '',
            **{campo: 0.0 for campo, _ in campos},
            '_pagadas_presente': False, '_logueo_presente': False,
        })
        item['empresa'] = row[0] or item['empresa']
        item['site'] = row[1] or item['site']
        item['industria'] = row[2] or item['industria']
        for campo, indice in campos:
            item[campo] += parse_numero(row[indice]) if row[indice] not in (None, '') else 0
        item['_pagadas_presente'] |= row[14] not in (None, '')
        item['_logueo_presente'] |= row[15] not in (None, '')

    # Cada hoja es una foto completa de los meses que contiene. Se reemplazan
    # sólo esos meses para que nombres corregidos no queden sumados dos veces.
    meses = {mes for mes, _cliente in grupos}
    if meses:
        HistoricoClienteMensual.query.filter(HistoricoClienteMensual.mes.in_(meses)).delete(
            synchronize_session=False
        )
    for (mes, cliente), item in grupos.items():
        base = {campo: item[campo] for campo, _ in campos
                if campo not in ('pagadas', 'logueo')}
        base.update({campo: item[campo] for campo in ('empresa', 'site', 'industria')})
        db.session.add(HistoricoClienteMensual(
            year=item['year'], mes=mes, cliente=cliente,
            datos_base=json.dumps(base, ensure_ascii=False),
            pagadas=item['pagadas'] if item['_pagadas_presente'] else None,
            logueo=item['logueo'] if item['_logueo_presente'] else None,
        ))
    return len(grupos)


@main_bp.route('/api/dashboard-operativo/importar', methods=['POST'])
@carga_requerida
def api_importar_dashboard_operativo():
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename.lower().endswith('.xlsx'):
        return jsonify({'success': False, 'errores': ['Seleccione un archivo Excel .xlsx']}), 400
    contenido = archivo.read()
    if len(contenido) > 25 * 1024 * 1024:
        return jsonify({'success': False, 'errores': ['El archivo supera el máximo de 25 MB']}), 400
    try:
        from openpyxl import load_workbook
        libro = load_workbook(io.BytesIO(contenido), data_only=True, read_only=True)
        nombre_hoja = next((nombre for nombre in libro.sheetnames if normalizar_header(nombre) == 'dashboard'), libro.sheetnames[0])
        hoja = libro[nombre_hoja]
    except Exception:
        return jsonify({'success': False, 'errores': ['No se pudo leer el archivo Excel']}), 400

    importadas, antes, despues, errores = 0, [], [], []
    for numero_fila, row in enumerate(hoja.iter_rows(min_row=3, values_only=True), 3):
        valores = list(row)
        columnas_necesarias = len(DASHBOARD_COLUMNAS) + 1  # A vacía + B:BC
        if len(valores) < columnas_necesarias:
            valores += [None] * (columnas_necesarias - len(valores))
        fecha, cliente, campania = valores[5], str(valores[6] or '').strip(), str(valores[7] or '').strip()
        if not isinstance(fecha, (datetime, date)) or not cliente or not campania:
            continue
        clave_mes = fecha.strftime('%Y-%m')
        year = fecha.year
        registro = DashboardOperativo.query.filter_by(mes=clave_mes, cliente=cliente, campania=campania).first()
        antes.append(registro.to_dict() if registro else None)
        if not registro:
            registro = DashboardOperativo(year=year, mes=clave_mes, cliente=cliente, campania=campania)
            registro.bajas_manual = parse_numero(valores[40]) if valores[40] not in (None, '') else 0
            db.session.add(registro)
        datos = {clave: valor_dashboard_json(valores[indice + 1]) for indice, clave in enumerate(DASHBOARD_COLUMNAS)}
        datos['mes'] = clave_mes
        datos['cliente'] = cliente
        datos['campania'] = campania
        datos.pop('agentes_baja', None)
        registro.year, registro.mes, registro.cliente, registro.campania = year, clave_mes, cliente, campania
        registro.datos = json.dumps(datos, ensure_ascii=False)
        db.session.flush()
        despues.append(registro.to_dict())
        importadas += 1
    if not importadas:
        db.session.rollback()
        return jsonify({'success': False, 'errores': errores or ['No se encontraron filas válidas en la hoja Dashboard']}), 400
    historicas = importar_historico_desde_libro(libro)
    registrar_historial('importacion', 'dashboard_operativo', archivo.filename,
                        f'Dashboard operativo importado: {importadas} fila(s); Histórico: {historicas} fila(s)',
                        antes={'filas': antes}, despues={'filas': despues})
    db.session.commit()
    mensaje = f'{importadas} fila(s) de Dashboard importada(s).'
    if historicas:
        mensaje += f' Histórico actualizado exactamente con {historicas} fila(s).'
    else:
        mensaje += ' El archivo no contenía una hoja Histórico.'
    return jsonify({'success': True, 'mensaje': mensaje})


@main_bp.route('/api/dashboard-operativo/<int:registro_id>/bajas', methods=['POST'])
@edicion_requerida
def api_guardar_bajas_dashboard(registro_id):
    registro = DashboardOperativo.query.get_or_404(registro_id)
    data = request.get_json(silent=True) or {}
    try:
        bajas = parse_numero(data.get('bajas'))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['La cantidad de bajas no es válida']}), 400
    if bajas < 0:
        return jsonify({'success': False, 'errores': ['Las bajas no pueden ser negativas']}), 400
    antes = registro.to_dict()
    registro.bajas_manual = bajas
    db.session.flush()
    registrar_historial('edicion', 'dashboard_operativo', registro.id,
                        f'Bajas actualizadas: {registro.cliente} / {registro.campania} / {registro.mes}',
                        antes={'filas': [antes]}, despues={'filas': [registro.to_dict()]})
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Bajas guardadas', 'bajas': bajas})


@main_bp.route('/api/historico-clientes', methods=['GET'])
@login_requerido
def api_historico_clientes():
    year = int(request.args.get('year') or anio_operativo())
    mes_filtro = str(request.args.get('mes') or '').strip()
    # Histórico es la única fuente de los indicadores. Los valores importados
    # no se sustituyen durante la lectura por Dashboard ni por Facturación.
    consolidadas = {}
    campos_suma = (
        'horas_dotacion_activa', 'horas_ausentismo', 'dotacion_promedio',
        'bajas', 'horas_requeridas', 'horas_realizadas', 'dotacion_requerida',
    )
    for registro in HistoricoClienteMensual.query.filter_by(year=year).all():
        if mes_filtro and registro.mes != mes_filtro:
            continue
        base = registro.base_dict()
        fila = {
            'id': registro.id, 'mes': registro.mes, 'year': year,
            'cliente': registro.cliente, 'empresa': base.get('empresa'),
            'site': base.get('site'), 'industria': base.get('industria'),
            **{campo: float(base.get(campo) or 0) for campo in campos_suma},
            'pagadas': float(registro.pagadas) if registro.pagadas is not None else None,
            'logueo': float(registro.logueo) if registro.logueo is not None else None,
            'fuentes': ['historico'],
            'fuentes_campos': {campo: 'historico' for campo in (
                'horas', 'operativos', 'dotacion_requerida', 'pagadas_logueo')},
        }
        clave = (registro.mes, normalizar_header(registro.cliente))
        destino = consolidadas.get(clave)
        if destino is None:
            consolidadas[clave] = dict(fila)
            continue
        for campo in campos_suma:
            destino[campo] = float(destino.get(campo) or 0) + float(fila.get(campo) or 0)
        for campo in ('pagadas', 'logueo'):
            valores = [valor for valor in (destino.get(campo), fila.get(campo)) if valor is not None]
            destino[campo] = sum(float(valor) for valor in valores) if valores else None
        if destino.get('id') is None and fila.get('id') is not None:
            destino['id'] = fila['id']
        for campo in ('empresa', 'site', 'industria'):
            destino[campo] = destino.get(campo) or fila.get(campo)
        destino['fuentes'] = list(dict.fromkeys((destino.get('fuentes') or []) + (fila.get('fuentes') or [])))
        for campo, fuente in (fila.get('fuentes_campos') or {}).items():
            actual = destino.setdefault('fuentes_campos', {}).get(campo)
            if actual and fuente and fuente not in actual.split('+'):
                destino['fuentes_campos'][campo] = f'{actual}+{fuente}'
            elif not actual:
                destino['fuentes_campos'][campo] = fuente
    filas = list(consolidadas.values())
    for fila in filas:
        req, real = float(fila.get('horas_requeridas') or 0), float(fila.get('horas_realizadas') or 0)
        activa, ausencia = float(fila.get('horas_dotacion_activa') or 0), float(fila.get('horas_ausentismo') or 0)
        dot, bajas = float(fila.get('dotacion_promedio') or 0), float(fila.get('bajas') or 0)
        pagadas, logueo = fila.get('pagadas'), fila.get('logueo')
        fila.update({
            'cumplimiento_horas': real / req if req else None,
            'abs': ausencia / activa if activa else None,
            'rotacion': bajas / dot if dot else None,
            'eficiencia': float(pagadas) / float(logueo) if pagadas is not None and logueo else None,
        })
    filas.sort(key=lambda fila: (fila['mes'], normalizar_header(fila['cliente'])))
    meses = sorted({fila['mes'] for fila in filas})
    return jsonify({'success': True, 'year': year, 'meses': meses, 'filas': filas})


def cliente_cumplimiento_facturacion(nombre):
    clave = normalizar_header(nombre)
    if clave.startswith('personal'):
        return 'Personal'
    if clave.startswith('santander'):
        return 'Santander'
    if clave.startswith('naturgy'):
        return 'Naturgy'
    equivalencias = {
        'bbva seguros': 'BBVA', 'bice': 'Bice', 'bsf carrefour': 'Bsf Carrefour',
        'cachamai': 'Cachamai', 'gire': 'GIRE', 'galicia seguros': 'Galicia',
        'river plate': 'River Plate', 'unicef': 'Unicef',
    }
    return equivalencias.get(clave, nombre)


@main_bp.route('/api/cumplimiento-horas-clientes', methods=['GET'])
@login_requerido
def api_cumplimiento_horas_clientes():
    """Cumplimiento de horas exactamente desde la base histórica importada."""
    year = int(request.args.get('year') or anio_operativo())
    grupos = {}

    def nuevo(mes, cliente):
        return {'mes': mes, 'year': year, 'cliente': cliente,
                'objetivo': 0.0, 'realizado': 0.0}

    for registro in HistoricoClienteMensual.query.filter_by(year=year).all():
        cliente = cliente_cumplimiento_facturacion(registro.cliente)
        item = grupos.setdefault((registro.mes, cliente), nuevo(registro.mes, cliente))
        datos = registro.base_dict()
        item['objetivo'] += float(datos.get('horas_requeridas') or 0)
        item['realizado'] += float(datos.get('horas_realizadas') or 0)

    filas = []
    for item in grupos.values():
        objetivo, realizado = item['objetivo'], item['realizado']
        if objetivo or realizado:
            filas.append({'mes': item['mes'], 'year': year, 'cliente': item['cliente'],
                          'horas_requeridas': round(objetivo, 6),
                          'horas_realizadas': round(realizado, 6)})
    filas.sort(key=lambda fila: (fila['mes'], fila['cliente'].lower()))
    return jsonify({'success': True, 'year': year, 'filas': filas})


def construir_apertura_desvios_clientes(year):
    """Replica la apertura mensual del libro, desde la facturación vigente."""
    grupos = {}
    grupos_campania = {}

    def acumular(destino, clave, nombre, mes, registro, campania=None):
        item = destino.setdefault(clave, {'cliente': nombre, 'mes': mes, 'campania': campania,
            'horas_objetivo': 0.0, 'horas_facturadas': 0.0, 'objetivo_horas': 0.0,
            'objetivo_variable': 0.0, 'facturado_horas': 0.0, 'facturado_variable': 0.0,
            'bonos_penalizaciones': 0.0, 'control_objetivo': 0.0, 'control_facturado': 0.0})
        item['horas_objetivo'] += float(registro.horas_objetivo or 0)
        item['horas_facturadas'] += float(registro.horas_facturadas or 0)
        item['objetivo_horas'] += float(registro.objetivo_facturacion_horas or 0)
        item['objetivo_variable'] += float(registro.variable_objetivo or 0)
        item['facturado_horas'] += float(registro.facturado_horas_control or 0)
        item['facturado_variable'] += float(registro.variable_productivo_control or 0)
        item['bonos_penalizaciones'] += float(registro.penalizaciones_bonos_control or 0)
        item['control_objetivo'] += float(registro.control_objetivo_total or 0)
        item['control_facturado'] += float(registro.control_total_facturado or 0)

    for registro in facturacion_por_anio(Facturacion2026.query, year).all():
        mes_apertura = registro.mes_apertura_origen or registro.mes
        for nombre in (registro.cliente, 'TOTAL GENERAL'):
            clave = (normalizar_header(nombre), mes_apertura)
            acumular(grupos, clave, nombre, mes_apertura, registro)
        campania = (registro.campania or '').strip() or 'Sin campaña'
        clave_campania = (normalizar_header(registro.cliente), normalizar_header(campania), mes_apertura)
        acumular(grupos_campania, clave_campania, registro.cliente, mes_apertura, registro, campania)
    ultimo_mes_con_datos = max((item['mes'] for item in grupos.values()
        if item['control_objetivo'] or item['control_facturado'] or item['objetivo_horas']
        or item['objetivo_variable'] or item['facturado_horas'] or item['facturado_variable']), default='')
    def calcular(items):
        filas = []
        for item in items:
            objetivo = item['objetivo_horas'] + item['objetivo_variable']
            alcanzado = item['facturado_horas'] + item['facturado_variable']
            horas = item['facturado_horas'] - item['objetivo_horas']
            variable = item['facturado_variable'] - item['objetivo_variable']
            total = horas + variable + item['bonos_penalizaciones']
            cumplimiento_horas = item['horas_facturadas'] / item['horas_objetivo'] if item['horas_objetivo'] else None
            cumplimiento_facturacion = alcanzado / objetivo if objetivo else None
            # El libro deja vacíos los meses sin objetivo ni facturación de control.
            if (not item['control_objetivo'] and not item['control_facturado'] and not objetivo and not alcanzado
                    and item['mes'] >= ultimo_mes_con_datos):
                continue
            filas.append({'cliente': item['cliente'], 'campania': item['campania'], 'mes': item['mes'],
                'cumplimiento_horas': cumplimiento_horas,
                'valor_hora': cumplimiento_facturacion / cumplimiento_horas if cumplimiento_horas and cumplimiento_facturacion is not None else None,
                'cumplimiento_facturacion': cumplimiento_facturacion,
                'horas': horas, 'variable': variable, 'bonos_penalizaciones': item['bonos_penalizaciones'],
                'porcentaje_desvio': total / objetivo if objetivo else None, 'total': total})
        filas.sort(key=lambda item: (item['cliente'] == 'TOTAL GENERAL', normalizar_header(item['cliente']),
                                     normalizar_header(item['campania']), item['mes']))
        return filas
    from app.apertura_desvios import incorporar_recuperacion_parcial
    datos = {'success': True, 'year': year, 'filas': calcular(grupos.values()),
             'campanias': calcular(grupos_campania.values())}
    return incorporar_recuperacion_parcial(datos, ((item['cliente'], item['mes']) for item in grupos.values()))


@main_bp.route('/api/apertura-desvios-clientes', methods=['GET'])
@login_requerido
def api_apertura_desvios_clientes():
    try:
        year = int(request.args.get('year') or anio_operativo())
        if not 2020 <= year <= 2100:
            raise ValueError
    except ValueError:
        return jsonify({'success': False, 'errores': ['Año no válido']}), 400
    from app.apertura_desvios import ORDEN_ORIGEN
    data = construir_apertura_desvios_clientes(year)
    data['orden_clientes'] = list(ORDEN_ORIGEN)
    return jsonify(data)


@main_bp.route('/api/apertura-desvios-clientes/exportar', methods=['GET'])
@login_requerido
def exportar_apertura_desvios_clientes():
    from app.apertura_desvios import exportar_apertura
    try:
        year = int(request.args.get('year') or anio_operativo())
        mes = request.args.get('mes', '')
        if not 2020 <= year <= 2100 or (mes and mes not in {f'{n:02}' for n in range(1, 13)}):
            raise ValueError
    except ValueError:
        return jsonify({'success': False, 'errores': ['Año o mes no válido']}), 400
    cliente = request.args.get('cliente', '').strip()
    campania = request.args.get('campania', '').strip()
    salida = exportar_apertura(construir_apertura_desvios_clientes(year), cliente, campania, mes)
    return send_file(salida, as_attachment=True,
                     download_name=f'Apertura_desvios_{year}.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@main_bp.route('/api/cumplimiento-facturacion-clientes', methods=['GET'])
@login_requerido
def api_cumplimiento_facturacion_clientes():
    year = int(request.args.get('year') or anio_operativo())
    filas = {}
    def obtener(cliente):
        return filas.setdefault(cliente, {
            'cliente': cliente, 'objetivo_horas': 0, 'objetivo_variable': 0,
            'objetivo_penalizaciones_bonos': 0, 'alcanzado_horas': 0,
            'alcanzado_variable': 0, 'alcanzado_penalizaciones_bonos': 0,
        })

    registros = facturacion_por_anio(Facturacion2026.query, year).all()
    for registro in registros:
        if registro.es_next_gen:
            continue
        item = obtener(cliente_cumplimiento_facturacion(registro.cliente))
        item['objetivo_horas'] += float(registro.objetivo_facturacion_horas or 0)
        item['objetivo_variable'] += float(registro.variable_objetivo or 0)
        item['alcanzado_horas'] += float(registro.facturado_horas_control or 0)
        item['alcanzado_variable'] += float(registro.variable_productivo_control or 0)
        item['alcanzado_penalizaciones_bonos'] += float(registro.penalizaciones_bonos_control or 0)

    salida = []
    for item in filas.values():
        item['objetivo_total'] = item['objetivo_horas'] + item['objetivo_variable'] + item['objetivo_penalizaciones_bonos']
        item['alcanzado_total'] = item['alcanzado_horas'] + item['alcanzado_variable'] + item['alcanzado_penalizaciones_bonos']
        item['desvio_horas'] = item['alcanzado_horas'] - item['objetivo_horas']
        item['desvio_variable'] = item['alcanzado_variable'] - item['objetivo_variable']
        item['desvio_penalizaciones_bonos'] = item['alcanzado_penalizaciones_bonos'] - item['objetivo_penalizaciones_bonos']
        item['desvio_total'] = item['alcanzado_total'] - item['objetivo_total']
        item['porcentaje_desvio'] = item['desvio_total'] / item['objetivo_total'] if item['objetivo_total'] else None
        if item['objetivo_total'] or item['alcanzado_total']:
            salida.append({clave: round(valor, 6) if isinstance(valor, float) else valor for clave, valor in item.items()})
    orden_excel = [
        'Personal', 'Santander', 'BBVA', 'Qualia', 'Assurant', 'GIRE', 'Autotekne',
        'Invertir Online', 'Cachamai', 'Bice', 'Farmapay', 'Yamaha', 'Johnson & Johnson',
        'Banco Comafi', 'BiBank', 'Openpay', 'Banco Piano', 'Metrogas', 'Spazios',
        'Supervielle Seguros', 'Shipnow', 'Supervielle', 'Leiva Joyas', 'Naturgy',
        'Bsf Carrefour', 'Mirgor', 'Omint', 'River Plate', 'Unicef', 'Galicia', 'BNA',
    ]
    indice_orden = {cliente: indice for indice, cliente in enumerate(orden_excel)}
    salida.sort(key=lambda item: (indice_orden.get(item['cliente'], 999), item['cliente'].lower()))
    ruta_historico = os.path.join(current_app.root_path, 'data', 'cumplimiento_facturacion_historico.json')
    with open(ruta_historico, encoding='utf-8') as archivo:
        historico = json.load(archivo)
    resumen_anual = []
    for anio, valores in historico.items():
        horas = float(valores.get('horas') or 0)
        variable = float(valores.get('variable') or 0)
        bonos = float(valores.get('bonos_penalizaciones') or 0)
        resumen_anual.append({
            'year': int(anio), 'horas': horas, 'variable': variable,
            'bonos_penalizaciones': bonos, 'total': horas + variable + bonos,
            'porcentaje_desvio': valores.get('porcentaje_desvio'),
        })
    objetivo_actual = sum(float(item['objetivo_total'] or 0) for item in salida)
    horas_actual = sum(float(item['desvio_horas'] or 0) for item in salida)
    variable_actual = sum(float(item['desvio_variable'] or 0) for item in salida)
    bonos_actual = sum(float(item['desvio_penalizaciones_bonos'] or 0) for item in salida)
    total_actual = horas_actual + variable_actual + bonos_actual
    if salida:
        resumen_anual = [item for item in resumen_anual if item['year'] != year]
        resumen_anual.append({
            'year': year, 'horas': horas_actual, 'variable': variable_actual,
            'bonos_penalizaciones': bonos_actual, 'total': total_actual,
            'porcentaje_desvio': total_actual / objetivo_actual if objetivo_actual else None,
        })
    anios_facturacion = anios_facturacion_disponibles()
    anios_disponibles = sorted({int(anio) for anio in historico} | anios_facturacion)
    resumen_anual.sort(key=lambda item: item['year'], reverse=True)
    return jsonify({'success': True, 'year': year, 'anios': anios_disponibles,
                    'filas': salida, 'resumen_anual': resumen_anual})


@main_bp.route('/api/comparativo-interanual', methods=['GET'])
@login_requerido
def api_comparativo_interanual():
    year = int(request.args.get('year') or anio_operativo())
    anterior = year - 1
    ruta_historico = os.path.join(current_app.root_path, 'data', 'comparativo_interanual_historico.json')
    with open(ruta_historico, encoding='utf-8') as archivo:
        historico = json.load(archivo)
    base = historico.get(str(anterior), {})
    cumplimiento_anterior = base.get('cumplimiento_facturacion', [None] * 12)
    desvio_anterior = base.get('desvio_facturacion', [None] * 12)

    registros = facturacion_por_anio(Facturacion2026.query, year).all()
    acumulados = {mes: {'obj_fact': 0.0, 'real_fact': 0.0, 'obj_hs': 0.0, 'real_hs': 0.0, 'cantidad': 0} for mes in range(1, 13)}
    for registro in registros:
        if registro.es_next_gen:
            continue
        mes = int(registro.mes[5:7])
        item = acumulados[mes]
        item['obj_fact'] += float(registro.objetivo_facturacion_horas or 0) + float(registro.variable_objetivo or 0)
        item['real_fact'] += float(registro.total_facturado_control or 0)
        item['obj_hs'] += float(registro.horas_objetivo or 0)
        item['real_hs'] += float(registro.horas_facturadas or 0)
        item['cantidad'] += 1

    meses = []
    for numero in range(1, 13):
        actual = acumulados[numero]
        cargado = actual['cantidad'] > 0 and actual['obj_fact'] != 0
        desvio = actual['real_fact'] - actual['obj_fact'] if cargado else None
        cumplimiento = actual['real_fact'] / actual['obj_fact'] if cargado else None
        meses.append({
            'numero': numero, 'nombre': calendar.month_abbr[numero].lower(),
            'cumplimiento_anterior': cumplimiento_anterior[numero - 1] if numero <= len(cumplimiento_anterior) else None,
            'desvio_anterior': desvio_anterior[numero - 1] if numero <= len(desvio_anterior) else None,
            'cumplimiento_actual': cumplimiento, 'desvio_actual': desvio, 'cargado': cargado,
        })

    def resumen(indices):
        items = [acumulados[i] for i in indices if acumulados[i]['cantidad'] and acumulados[i]['obj_fact']]
        obj_fact = sum(x['obj_fact'] for x in items)
        real_fact = sum(x['real_fact'] for x in items)
        obj_hs = sum(x['obj_hs'] for x in items)
        real_hs = sum(x['real_hs'] for x in items)
        return {
            'cumplimiento_horas': real_hs / obj_hs if obj_hs else None,
            'cumplimiento_facturacion': real_fact / obj_fact if obj_fact else None,
            'desvio_facturacion': real_fact - obj_fact if obj_fact else None,
        }

    trimestres_actual = [resumen(range(inicio, inicio + 3)) for inicio in (1, 4, 7, 10)]
    anual_actual = resumen(range(1, 13))
    ant_hs = base.get('cumplimiento_horas_trimestral', [None] * 4)
    ant_fact = base.get('cumplimiento_facturacion_trimestral', [None] * 4)
    ant_desv = base.get('desvio_facturacion_trimestral', [None] * 4)
    trimestres_anterior = [{'cumplimiento_horas': ant_hs[i], 'cumplimiento_facturacion': ant_fact[i], 'desvio_facturacion': ant_desv[i]} for i in range(4)]
    def anual_desde_trimestres(items):
        validos = [x for x in items if x['cumplimiento_facturacion'] is not None]
        return {
            'cumplimiento_horas': sum(x['cumplimiento_horas'] for x in validos) / len(validos) if validos else None,
            'cumplimiento_facturacion': sum(x['cumplimiento_facturacion'] for x in validos) / len(validos) if validos else None,
            'desvio_facturacion': sum(x['desvio_facturacion'] for x in validos) if validos else None,
        }
    anual_anterior = {
        'cumplimiento_horas': base.get('cumplimiento_horas_anual'),
        'cumplimiento_facturacion': base.get('cumplimiento_facturacion_anual'),
        'desvio_facturacion': base.get('desvio_facturacion_anual'),
    }
    if not any(valor is not None for valor in anual_anterior.values()):
        anual_anterior = anual_desde_trimestres(trimestres_anterior)
    return jsonify({'success': True, 'year': year, 'anterior': anterior, 'meses': meses,
                    'actual': {'anual': anual_actual, 'trimestres': trimestres_actual},
                    'anterior_datos': {'anual': anual_anterior, 'trimestres': trimestres_anterior}})


@main_bp.route('/api/historico-clientes/manual', methods=['POST'])
@edicion_requerida
def api_guardar_manual_historico():
    data = request.get_json(silent=True) or {}
    mes, cliente = str(data.get('mes') or ''), str(data.get('cliente') or '').strip()
    if not re.match(r'^\d{4}-\d{2}$', mes) or not cliente:
        return jsonify({'success': False, 'errores': ['Mes y cliente son obligatorios']}), 400
    registro = HistoricoClienteMensual.query.filter_by(mes=mes, cliente=cliente).first()
    if not registro:
        registro = HistoricoClienteMensual(year=int(mes[:4]), mes=mes, cliente=cliente, datos_base='{}')
        db.session.add(registro)
    antes = registro.to_dict()
    registro.pagadas = parse_numero(data.get('pagadas')) if data.get('pagadas') not in (None, '') else None
    registro.logueo = parse_numero(data.get('logueo')) if data.get('logueo') not in (None, '') else None
    db.session.flush()
    registrar_historial('edicion', 'historico_cliente', registro.id,
                        f'Pagadas y logueo: {cliente} / {mes}', antes=antes, despues=registro.to_dict())
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Pagadas y logueo guardados'})


@main_bp.route('/api/variacion-anual', methods=['GET'])
@login_requerido
def api_variacion_anual():
    year = int(request.args.get('year') or anio_operativo())
    anterior = year - 1
    meses = opciones_meses_proyeccion(year)
    claves = [item['value'] for item in meses]
    nombres = [item['label'] for item in meses]

    def horas_reales(anio):
        filas = facturacion_por_anio(Facturacion2026.query.with_entities(
            Facturacion2026.mes, func.sum(Facturacion2026.horas_facturadas)
        ), anio).group_by(Facturacion2026.mes).all()
        resultado = {mes: round(float(total or 0), 2) for mes, total in filas}
        if resultado:
            return resultado
        historico = {}
        for registro in HistoricoClienteMensual.query.filter_by(year=anio).all():
            historico[registro.mes] = historico.get(registro.mes, 0) + float(registro.base_dict().get('horas_realizadas') or 0)
        return {mes: round(total, 2) for mes, total in historico.items()}

    reales_actual = horas_reales(year)
    reales_anterior = horas_reales(anterior)
    # Las aperturas PLP desglosan las mismas horas de Personal para valorizarlas;
    # no son horas adicionales y por eso no deben duplicar el total interanual.
    proyectadas = dict(ProyeccionMatriz.query.with_entities(
        ProyeccionMatriz.mes,
        func.sum(ProyeccionMatriz.horas_requeridas * ProyeccionMatriz.porcentaje_cumplimiento / 100),
    ).filter(
        ProyeccionMatriz.mes.in_(claves),
        db.or_(ProyeccionMatriz.tipo_plp.is_(None), ProyeccionMatriz.tipo_plp == ''),
    ).group_by(ProyeccionMatriz.mes).all())
    meses_reales = [mes for mes in claves if mes in reales_actual]
    corte = max(meses_reales) if meses_reales else None
    filas = []
    for indice, (mes, nombre) in enumerate(zip(claves, nombres), 1):
        clave_anterior = f'{anterior}-{indice:02d}'
        es_real = bool(corte and mes <= corte)
        actual = reales_actual.get(mes, 0) if es_real else float(proyectadas.get(mes) or 0)
        base = float(reales_anterior.get(clave_anterior) or 0)
        filas.append({'mes': mes, 'nombre': nombre, 'anterior': round(base, 2), 'actual': round(actual, 2),
                      'tipo': 'real' if es_real else 'proyectado', 'diferencia': round(actual - base, 2),
                      'variacion': round((actual - base) / base, 6) if base else 0})
    indice_corte = len(meses_reales)
    total_anterior = sum(item['anterior'] for item in filas)
    total_actual = sum(item['actual'] for item in filas)
    acum_anterior = sum(item['anterior'] for item in filas[:indice_corte])
    acum_actual = sum(item['actual'] for item in filas[:indice_corte])
    return jsonify({'success': True, 'year': year, 'anterior': anterior, 'corte': corte, 'filas': filas,
                    'total': {'anterior': round(total_anterior, 2), 'actual': round(total_actual, 2),
                              'diferencia': round(total_actual-total_anterior, 2),
                              'variacion': round((total_actual-total_anterior)/total_anterior, 6) if total_anterior else 0},
                    'acumulado': {'meses': indice_corte, 'anterior': round(acum_anterior, 2), 'actual': round(acum_actual, 2),
                                  'diferencia': round(acum_actual-acum_anterior, 2),
                                  'variacion': round((acum_actual-acum_anterior)/acum_anterior, 6) if acum_anterior else 0}})


@main_bp.route('/api/variables', methods=['POST'])
@edicion_requerida
def api_guardar_variable():
    data = request.get_json(silent=True) or {}
    mes = mes_valido(str(data.get('mes') or '').strip())
    errores = []
    if not mes:
        errores.append('El mes no es valido')

    site = str(data.get('site') or '').strip()
    cliente = str(data.get('cliente') or '').strip()
    campania = str(data.get('campania') or '').strip()
    if not cliente:
        errores.append('El cliente es obligatorio')
    if not campania:
        errores.append('La campaña es obligatoria')

    try:
        porcentaje = parse_numero(data.get('porcentaje') if data.get('porcentaje') not in (None, '') else 0)
    except ValueError:
        porcentaje = 0
        errores.append('El porcentaje tiene un formato invalido')

    if errores:
        return jsonify({'success': False, 'errores': errores}), 400

    year = int(mes[:4])
    base_data = construir_variable_data(year)
    campania_valida = next((
        item for item in base_data['campanias']
        if item['site'] == site and item['cliente'] == cliente and item['campania'] == campania
    ), None)
    if not campania_valida:
        return jsonify({'success': False, 'errores': ['La campaña no existe en Facturación horas para el año seleccionado']}), 400

    variable = VariableCampania.query.filter_by(cliente=cliente, campania=campania, mes=mes).first()
    antes = variable.to_dict() if variable else None
    if not variable:
        variable = VariableCampania()
        db.session.add(variable)
    variable.site = site
    variable.cliente = cliente
    variable.campania = campania
    variable.year = year
    variable.mes = mes
    variable.porcentaje = porcentaje
    db.session.flush()
    despues = variable.to_dict()
    registrar_historial(
        'edicion' if antes else 'creacion',
        'variables',
        mes,
        f'Variable guardada: {cliente} / {campania} / {mes}',
        antes=antes,
        despues=despues,
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': 'Variable guardada',
        'variable': variable.to_dict(),
    })


@main_bp.route('/api/matriz-proyecciones/nuevo-anio', methods=['POST'])
@edicion_requerida
def api_matriz_proyecciones_nuevo_anio():
    """Crea el año siguiente desde la fotografía mensual más recientemente editada."""
    data = request.get_json(silent=True) or {}
    try:
        ultimo_year = int(data.get('year_base'))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['Seleccioná un año base válido']}), 400
    if not 2020 <= ultimo_year < 2100:
        return jsonify({'success': False, 'errores': ['El año base está fuera del rango permitido']}), 400
    if not ProyeccionMatriz.query.filter_by(year=ultimo_year).first():
        return jsonify({'success': False, 'errores': ['No hay proyecciones cargadas para usar como base']}), 400

    candidatas = ProyeccionMatriz.query.filter_by(year=ultimo_year).all()
    if not candidatas:
        return jsonify({'success': False, 'errores': ['El último año no contiene proyecciones']}), 400
    ahora = datetime.now()
    limite_calendario = f'{ahora.year}-{ahora.month:02d}'
    meses_disponibles = sorted({fila.mes for fila in candidatas})
    meses_hasta_hoy = [mes for mes in meses_disponibles if mes <= limite_calendario]
    # Si el año vigente contiene meses futuros, no se usan como fotografía:
    # agosto toma agosto y, cuando septiembre esté cargado, toma septiembre.
    mes_base = max(meses_hasta_hoy) if meses_hasta_hoy else max(meses_disponibles)
    base = [fila for fila in candidatas if fila.mes == mes_base]
    year_destino = int(ultimo_year) + 1
    if ProyeccionMatriz.query.filter_by(year=year_destino).first():
        return jsonify({
            'success': False,
            'errores': [f'El año {year_destino} ya tiene proyecciones. No se sobrescribió ningún dato.'],
        }), 409

    cargados = [nombre for modelo, nombre in (
        (ProyeccionPrecio, 'precios'), (VariableCampania, 'variables'),
        (PersonalDistribucionHoras, 'distribución de horas'),
    ) if modelo.query.filter_by(year=year_destino).first()]
    if cargados:
        return jsonify(success=False, errores=[
            f'El año {year_destino} ya tiene {", ".join(cargados)}. No se copió ni sobrescribió ningún dato. '
            'Revisá lo cargado antes de abrir el año desde una fotografía.']), 409

    feriados_destino = fechas_feriadas_activas(year_destino)
    creadas = []
    for numero_mes in range(1, 13):
        mes_destino = f'{year_destino}-{numero_mes:02d}'
        for origen in base:
            jornadas = [
                {
                    'dotacion_requerida': jornada.dotacion_requerida,
                    'carga_semanal': jornada.carga_semanal,
                    'carga_horaria': jornada.carga_horaria,
                }
                for jornada in origen.jornadas
            ]
            nueva = ProyeccionMatriz()
            aplicar_calculo_proyeccion(nueva, {
                'cliente': origen.cliente,
                'campania': origen.campania,
                'jornadas': jornadas,
                'dotacion_requerida': origen.dotacion_requerida,
                'carga_semanal': origen.carga_semanal,
                'carga_horaria': origen.carga_horaria,
                'porcentaje_cumplimiento': origen.porcentaje_cumplimiento,
                'tipo_plp': origen.tipo_plp,
                'horas_carga_manual': origen.horas_carga_manual,
                'horas_requeridas_manual': origen.horas_requeridas if origen.horas_carga_manual else None,
                'carga_semanal_plp': origen.carga_semanal,
                'carga_horaria_plp': origen.carga_horaria,
            }, mes_destino, feriados_destino)
            db.session.add(nueva)
            creadas.append(nueva)

    def filas_mes(modelo):
        return modelo.query.filter_by(year=ultimo_year, mes=mes_base).all()

    precios_base = filas_mes(ProyeccionPrecio)
    variables_base = filas_mes(VariableCampania)
    distribuciones_base = filas_mes(PersonalDistribucionHoras)
    for numero_mes in range(1, 13):
        mes_destino = f'{year_destino}-{numero_mes:02d}'
        for origen in precios_base:
            db.session.add(ProyeccionPrecio(
                site=origen.site, cliente=origen.cliente, campania=origen.campania,
                year=year_destino, mes=mes_destino, precio_base=origen.precio_base,
                alcance_porcentaje=origen.alcance_porcentaje, precio_final=origen.precio_final,
                importe_fijo_mensual=origen.importe_fijo_mensual,
            ))
        for origen in variables_base:
            db.session.add(VariableCampania(
                site=origen.site, cliente=origen.cliente, campania=origen.campania,
                year=year_destino, mes=mes_destino, porcentaje=origen.porcentaje,
            ))
        for origen in distribuciones_base:
            db.session.add(PersonalDistribucionHoras(
                servicio=origen.servicio, year=year_destino,
                mes=mes_destino, porcentaje_diurno=origen.porcentaje_diurno,
            ))

    db.session.flush()
    resumen = {
        'year_base': ultimo_year,
        'mes_base': mes_base,
        'year_destino': year_destino,
        'campanias': len(base),
        'proyecciones': len(creadas),
        'precios': len(precios_base) * 12,
        'variables': len(variables_base) * 12,
        'distribuciones_personal': len(distribuciones_base) * 12,
        'feriados': 0,
        'feriados_existentes': len(feriados_destino),
    }
    registrar_historial(
        'creacion', 'matriz_proyecciones', str(year_destino),
        f'Nuevo año {year_destino} generado desde {mes_base}',
        despues=resumen,
        detalle='Fotografía del último mes actualizado repetida en los 12 meses; feriados no copiados.',
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'Año {year_destino} creado desde la fotografía de {mes_base}. No se copiaron feriados; se conservan {len(feriados_destino)} feriados activos ya configurados para ese año.',
        **resumen,
    })


@main_bp.route('/api/matriz-proyecciones', methods=['GET'])
@login_requerido
def api_matriz_proyecciones():
    year = int(request.args.get('year') or anio_operativo())
    if recalcular_proyecciones_plp_year(year):
        db.session.commit()
    meses = [item['value'] for item in opciones_meses_proyeccion(year)]
    registros = ProyeccionMatriz.query.filter(ProyeccionMatriz.mes.in_(meses)).order_by(
        ProyeccionMatriz.cliente,
        ProyeccionMatriz.campania,
        ProyeccionMatriz.mes,
    ).all()
    pares = filas_maestras_proyeccion()
    return jsonify({
        'success': True,
        'year': year,
        'meses': opciones_meses_proyeccion(year),
        'asociaciones': pares,
        'feriados': [feriado.to_dict() for feriado in FeriadoOperativo.query.filter_by(year=year, activo=True).all()],
        'cargas_semanales': list(CARGAS_SEMANALES_PROYECCION),
        'proyecciones': [
            {**registro.to_dict(), 'mes_label': etiqueta_mes_proyeccion(registro.mes)}
            for registro in registros
        ],
    })


@main_bp.route('/api/suma-fija', methods=['GET'])
@login_requerido
def api_suma_fija():
    year = int(request.args.get('year') or anio_operativo())
    meses_info = opciones_meses_proyeccion(year)
    meses = [item['value'] for item in meses_info]
    registros = ProyeccionPrecio.query.filter(ProyeccionPrecio.mes.in_(meses)).order_by(
        ProyeccionPrecio.cliente, ProyeccionPrecio.campania, ProyeccionPrecio.mes,
    ).all()
    filas = {
        (normalizar_header(item['cliente']), normalizar_header(item['campania'])): {
            'site': item['site'], 'cliente': item['cliente'], 'campania': item['campania'],
            'meses': {mes: {'id': None, 'monto': 0} for mes in meses},
        }
        for item in filas_maestras_proyeccion()
    }
    for registro in registros:
        clave = (normalizar_header(registro.cliente), normalizar_header(registro.campania))
        fila = filas.setdefault(clave, {
            'site': registro.site or '',
            'cliente': registro.cliente,
            'campania': registro.campania,
            'meses': {mes: {'id': None, 'monto': 0} for mes in meses},
        })
        fila['meses'][registro.mes] = {
            'id': registro.id,
            'monto': round(registro.importe_fijo_mensual or 0, 2),
        }
    return jsonify({
        'success': True, 'year': year, 'meses': meses_info,
        'filas': list(filas.values()),
    })


@main_bp.route('/api/suma-fija', methods=['POST'])
@edicion_requerida
def api_guardar_suma_fija():
    data = request.get_json(silent=True) or {}
    precio_id = data.get('id')
    try:
        monto = parse_numero(data.get('monto'))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['El importe fijo no es válido']}), 400
    if monto < 0:
        return jsonify({'success': False, 'errores': ['La suma fija no puede ser negativa']}), 400
    precio = ProyeccionPrecio.query.get(precio_id) if precio_id else None
    creado = False
    if not precio:
        cliente = str(data.get('cliente') or '').strip()
        campania = str(data.get('campania') or '').strip()
        mes = mes_valido(data.get('mes'))
        if not cliente or not campania or not mes:
            return jsonify({'success': False, 'errores': ['Cuenta, campaña y mes son obligatorios']}), 400
        precio = ProyeccionPrecio.query.filter_by(cliente=cliente, campania=campania, mes=mes).first()
        if not precio:
            precio = ProyeccionPrecio(
                site=str(data.get('site') or sites_por_clave_precio(cliente, campania) or '').strip(),
                cliente=cliente, campania=campania, year=int(mes[:4]), mes=mes,
                precio_base=0, alcance_porcentaje=100, precio_final=0,
                importe_fijo_mensual=0,
            )
            db.session.add(precio)
            creado = True
    antes = None if creado else precio.to_dict()
    precio.importe_fijo_mensual = monto
    db.session.flush()
    registrar_historial(
        'creacion' if creado else 'edicion', 'matriz_precios', precio.id,
        f'Suma fija > {precio.cliente} / {precio.campania} / {precio.mes}: {monto}',
        detalle='Importe mensual por dotación aplicado en Facturación horas',
        antes={'precios': [antes]}, despues={'precios': [precio.to_dict()]},
    )
    db.session.commit()
    return jsonify({
        'success': True, 'mensaje': 'Suma fija actualizada',
        'registro': {'id': precio.id, 'monto': round(precio.importe_fijo_mensual or 0, 2)},
    })


@main_bp.route('/api/personal-distribucion', methods=['GET', 'POST'])
@edicion_si_mutacion_requerida
def api_personal_distribucion():
    if request.method == 'GET':
        year = int(request.args.get('year') or anio_operativo())
        filas = PersonalDistribucionHoras.query.filter_by(year=year).order_by(
            PersonalDistribucionHoras.mes,
            PersonalDistribucionHoras.servicio,
        ).all()
        por_clave = {(fila.servicio, fila.mes): fila.to_dict() for fila in filas}
        distribuciones = []
        for mes_info in opciones_meses_proyeccion(year):
            mes = mes_info['value']
            for servicio in SERVICIOS_PERSONAL:
                actual = por_clave.get((servicio, mes))
                if actual:
                    actual['heredado'] = False
                    distribuciones.append(actual)
                    continue
                anterior = distribucion_personal('', '', mes, servicio)
                porcentaje_diurno = anterior.porcentaje_diurno if anterior else 100
                distribuciones.append({
                    'id': None,
                    'servicio': servicio,
                    'year': year,
                    'mes': mes,
                    'porcentaje_diurno': porcentaje_diurno,
                    'porcentaje_nocturno': max(0, 100 - porcentaje_diurno),
                    'heredado': bool(anterior),
                })
        return jsonify({
            'success': True,
            'year': year,
            'servicios': list(SERVICIOS_PERSONAL),
            'meses': opciones_meses_proyeccion(year),
            'distribuciones': distribuciones,
        })

    data = request.get_json(silent=True) or {}
    try:
        year = int(data.get('year') or anio_operativo())
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['El año no es válido']}), 400
    entradas = data.get('distribuciones') if isinstance(data.get('distribuciones'), list) else []
    errores = []
    normalizadas = []
    for entrada in entradas:
        servicio = str(entrada.get('servicio') or '').strip()
        mes = mes_valido(entrada.get('mes'))
        try:
            porcentaje_diurno = parse_numero(entrada.get('porcentaje_diurno'))
        except (AttributeError, ValueError):
            porcentaje_diurno = -1
        if servicio not in SERVICIOS_PERSONAL:
            errores.append(f'Servicio de Personal no válido: {servicio or "vacío"}')
        elif not mes or int(mes[:4]) != year:
            errores.append(f'Mes no válido para {servicio}')
        elif not 0 <= porcentaje_diurno <= 100:
            errores.append(f'El porcentaje diurno de {servicio} debe estar entre 0 y 100')
        else:
            normalizadas.append((servicio, mes, porcentaje_diurno))
    if errores or not normalizadas:
        return jsonify({'success': False, 'errores': errores or ['No hay porcentajes para guardar']}), 400

    antes = []
    guardadas = []
    for servicio, mes, porcentaje_diurno in normalizadas:
        fila = PersonalDistribucionHoras.query.filter_by(servicio=servicio, mes=mes).first()
        antes.append(fila.to_dict() if fila else None)
        if not fila:
            fila = PersonalDistribucionHoras(servicio=servicio, year=year, mes=mes)
            db.session.add(fila)
        fila.porcentaje_diurno = porcentaje_diurno
        guardadas.append(fila)

    db.session.flush()
    proyecciones = ProyeccionMatriz.query.filter(ProyeccionMatriz.mes.in_([mes for _, mes, _ in normalizadas])).all()
    feriados = fechas_feriadas_activas(year)
    for proyeccion in proyecciones:
        if not servicio_personal_identificado(proyeccion.cliente, proyeccion.campania, proyeccion.tipo_plp):
            continue
        aplicar_calculo_proyeccion(proyeccion, {
            'cliente': proyeccion.cliente,
            'campania': proyeccion.campania,
            'jornadas': [jornada.to_dict() for jornada in proyeccion.jornadas],
            'porcentaje_cumplimiento': proyeccion.porcentaje_cumplimiento,
            'tipo_plp': proyeccion.tipo_plp,
            'horas_carga_manual': proyeccion.horas_carga_manual,
            'horas_requeridas_manual': proyeccion.horas_requeridas,
            'carga_semanal_plp': proyeccion.carga_semanal,
            'carga_horaria_plp': proyeccion.carga_horaria,
        }, proyeccion.mes, feriados)

    registrar_historial(
        'edicion',
        'personal_distribucion_horas',
        str(year),
        f'Distribución diurna/nocturna de Personal actualizada para {year}',
        antes={'distribuciones': antes},
        despues={'distribuciones': [fila.to_dict() for fila in guardadas]},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': 'Porcentajes de Personal guardados y proyecciones recalculadas',
        'distribuciones': [fila.to_dict() for fila in guardadas],
    })


@main_bp.route('/api/proyecciones-plp/edicion-masiva', methods=['POST'])
@edicion_requerida
def api_edicion_masiva_proyecciones_plp():
    """Actualiza varias filas PLP en una sola transacción, como una planilla."""
    data = request.get_json(silent=True) or {}
    try:
        year = int(data.get('year'))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['El año no es válido']}), 400
    if not 2020 <= year <= 2100:
        return jsonify({'success': False, 'errores': ['El año debe estar entre 2020 y 2100']}), 400

    entradas = data.get('filas') if isinstance(data.get('filas'), list) else []
    if not entradas:
        return jsonify({'success': False, 'errores': ['No hay filas PLP para guardar']}), 400
    if len(entradas) > 500:
        return jsonify({'success': False, 'errores': ['La edición masiva admite hasta 500 filas por operación']}), 400

    reemplazar_entrada = data.get('reemplazar_meses', [])
    if not isinstance(reemplazar_entrada, list):
        return jsonify({'success': False, 'errores': ['Los meses a reemplazar no son válidos']}), 400
    meses_reemplazo = []
    for valor in reemplazar_entrada:
        mes_reemplazo = mes_valido(valor)
        if not mes_reemplazo or int(mes_reemplazo[:4]) != year:
            return jsonify({'success': False, 'errores': [f'El mes a reemplazar “{valor}” no corresponde a {year}']}), 400
        if mes_reemplazo not in meses_reemplazo:
            meses_reemplazo.append(mes_reemplazo)

    errores = []
    normalizadas = []
    ids_recibidos = set()
    ids_a_eliminar = set()
    claves_recibidas = set()
    for numero, entrada in enumerate(entradas, start=1):
        try:
            registro_id = int(entrada['id']) if entrada.get('id') not in (None, '') else None
        except (TypeError, ValueError):
            registro_id = -1
        eliminar = entrada.get('eliminar') is True
        if eliminar:
            if not registro_id or registro_id == -1 or registro_id in ids_recibidos:
                errores.append(f'Fila {numero}: no se puede eliminar una fila sin identificador válido')
            else:
                ids_recibidos.add(registro_id)
                ids_a_eliminar.add(registro_id)
                normalizadas.append((registro_id, True, None, None, None, None, None, None, None))
            continue
        tipo = str(entrada.get('tipo_plp') or '').strip()
        mes = mes_valido(entrada.get('mes'))
        campania = str(entrada.get('campania') or '').strip()
        try:
            horas = parse_numero(entrada.get('horas'))
            carga_horaria = parse_numero(entrada.get('carga_horaria'))
            cumplimiento = parse_numero(entrada.get('porcentaje_cumplimiento'))
        except (TypeError, ValueError):
            horas, carga_horaria, cumplimiento = -1, -1, -1
        carga_semanal = normalizar_carga_semanal(entrada.get('carga_semanal') or 'L a V')
        clave = (tipo, mes, normalizar_header(campania))

        if registro_id == -1 or (registro_id and registro_id in ids_recibidos):
            errores.append(f'Fila {numero}: identificador inválido o repetido')
        elif tipo not in SERVICIOS_PERSONAL:
            errores.append(f'Fila {numero}: clasificación PLP no válida')
        elif not mes or int(mes[:4]) != year:
            errores.append(f'Fila {numero}: el mes no corresponde a {year}')
        elif not campania:
            errores.append(f'Fila {numero}: falta el nombre de campaña')
        elif len(campania) > 100:
            errores.append(f'Fila {numero}: la campaña supera los 100 caracteres')
        elif horas < 0:
            errores.append(f'Fila {numero}: las horas no pueden ser negativas')
        elif carga_horaria <= 0:
            errores.append(f'Fila {numero}: las horas de jornada deben ser mayores a cero')
        elif not 0 <= cumplimiento <= 1000:
            errores.append(f'Fila {numero}: el porcentaje de cumplimiento debe estar entre 0 y 1000')
        elif clave in claves_recibidas:
            errores.append(f'Fila {numero}: la campaña está repetida para la misma clasificación y mes')
        else:
            if registro_id:
                ids_recibidos.add(registro_id)
            claves_recibidas.add(clave)
            normalizadas.append((registro_id, False, tipo, mes, campania, horas, carga_semanal, carga_horaria, cumplimiento))
    if errores:
        return jsonify({'success': False, 'errores': errores[:30]}), 400
    for mes_reemplazo in meses_reemplazo:
        if not any(not eliminar and mes == mes_reemplazo for _, eliminar, _, mes, *_ in normalizadas):
            return jsonify({'success': False, 'errores': [
                f'El reemplazo de {mes_reemplazo} debe contener al menos una campaña con horas'
            ]}), 400

    registros_por_id = {}
    if ids_recibidos:
        registros_por_id = {
            registro.id: registro
            for registro in ProyeccionMatriz.query.filter(ProyeccionMatriz.id.in_(ids_recibidos)).all()
        }
        faltantes = sorted(ids_recibidos - set(registros_por_id))
        if faltantes:
            return jsonify({'success': False, 'errores': [f'No existen las proyecciones: {faltantes}']}), 404
        if any(not registro.tipo_plp or registro.year != year for registro in registros_por_id.values()):
            return jsonify({'success': False, 'errores': ['Una fila no pertenece al año o al módulo PLP seleccionado']}), 400

    if meses_reemplazo:
        claves_conservadas = {
            (tipo, mes, normalizar_header(campania))
            for _, eliminar, tipo, mes, campania, *_ in normalizadas
            if not eliminar and mes in meses_reemplazo
        }
        existentes_reemplazo = ProyeccionMatriz.query.filter(
            ProyeccionMatriz.year == year,
            ProyeccionMatriz.mes.in_(meses_reemplazo),
            ProyeccionMatriz.tipo_plp.isnot(None),
            ProyeccionMatriz.tipo_plp != '',
        ).all()
        for registro in existentes_reemplazo:
            clave = (registro.tipo_plp, registro.mes, normalizar_header(registro.campania))
            if clave not in claves_conservadas:
                ids_a_eliminar.add(registro.id)
                registros_por_id[registro.id] = registro

    antes = []
    guardadas = []
    eliminadas = []
    feriados = fechas_feriadas_activas(year)
    for registro_id in ids_a_eliminar:
        proyeccion = registros_por_id[registro_id]
        antes.append(snapshot_proyeccion(proyeccion))
        eliminadas.append(proyeccion.id)
        db.session.delete(proyeccion)
    if eliminadas:
        db.session.flush()
    for registro_id, eliminar, tipo, mes, campania, horas, carga_semanal, carga_horaria, cumplimiento in normalizadas:
        if eliminar:
            continue
        proyeccion = registros_por_id.get(registro_id) if registro_id else None
        duplicada = buscar_proyeccion_plp(tipo, campania, mes)
        if duplicada and duplicada.id != registro_id and duplicada.id not in ids_a_eliminar:
            # La grilla funciona como una planilla: la clave
            # clasificación + campaña + mes identifica el registro. Si el
            # usuario vuelve a cargar esa clave, se actualiza la fila existente
            # en lugar de rechazarla como duplicada.
            if proyeccion:
                antes.append(snapshot_proyeccion(proyeccion))
                eliminadas.append(proyeccion.id)
                db.session.delete(proyeccion)
                db.session.flush()
            proyeccion = duplicada
        antes.append(snapshot_proyeccion(proyeccion))
        if not proyeccion:
            proyeccion = ProyeccionMatriz()
            db.session.add(proyeccion)
        aplicar_calculo_proyeccion(proyeccion, {
            'cliente': 'Personal',
            'campania': campania,
            'tipo_plp': tipo,
            'horas_carga_manual': True,
            'horas_requeridas_manual': horas,
            'carga_semanal_plp': carga_semanal,
            'carga_horaria_plp': carga_horaria,
            'porcentaje_cumplimiento': cumplimiento,
            'jornadas': [],
        }, mes, feriados)
        guardadas.append(proyeccion)

    db.session.flush()
    registrar_historial(
        'edicion', 'proyeccion_matriz', str(year),
        (f'Reemplazo PLP {", ".join(meses_reemplazo)}: ' if meses_reemplazo else f'Edición rápida PLP {year}: ')
        + f'{len(guardadas)} guardada(s), {len(eliminadas)} eliminada(s)',
        antes={'proyecciones': antes},
        despues={'proyecciones': [snapshot_proyeccion(item) for item in guardadas], 'ids_eliminados': eliminadas},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': (f'PLP reemplazado para {", ".join(meses_reemplazo)}: ' if meses_reemplazo else 'PLP actualizado: ')
        + f'{len(guardadas)} guardada(s) y {len(eliminadas)} anterior(es) eliminada(s)',
        'proyecciones': [item.to_dict() for item in guardadas],
        'eliminadas': eliminadas,
        'meses_reemplazados': meses_reemplazo,
    })


@main_bp.route('/api/carga-datos-personal', methods=['GET'])
@login_requerido
def api_carga_datos_personal():
    """Datos PLP del año para la pantalla de carga específica de Personal."""
    try:
        year = int(request.args.get('year') or anio_operativo())
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['El año no es válido']}), 400
    if not 2020 <= year <= 2100:
        return jsonify({'success': False, 'errores': ['El año debe estar entre 2020 y 2100']}), 400
    meses = opciones_meses_proyeccion(year)
    claves_mes = [mes['value'] for mes in meses]
    registros = ProyeccionMatriz.query.filter(
        ProyeccionMatriz.mes.in_(claves_mes),
        ProyeccionMatriz.tipo_plp.isnot(None),
        ProyeccionMatriz.tipo_plp != '',
    ).order_by(ProyeccionMatriz.mes, ProyeccionMatriz.tipo_plp, ProyeccionMatriz.campania).all()
    return jsonify({
        'success': True,
        'year': year,
        'meses': meses,
        'servicios': list(SERVICIOS_PERSONAL),
        'cargas_semanales': list(CARGAS_SEMANALES_PROYECCION),
        'proyecciones': [registro.to_dict() for registro in registros],
    })


ENCABEZADOS_PROFORMA_PERSONAL = (
    'FDV', 'PERIODO', 'NEGOCIO', 'SITIO_PROVEEDOR', 'SEGMENTO', 'SUBSITIO',
    'TIPO_HORA', 'TOTAL_HORAS', 'PRECIO', 'MONTO_FIJO',
    'PORCENTAJE_BONO_KPI_VS', 'MONTO_VARIABLE_KPI_VS',
    'PORCENTAJE_BONO_AC', 'MONTO_VARIABLE_AC', 'MONTO_VARIABLE', 'TOTAL_PROYECCION',
)
TIPOS_PROFORMA_PERSONAL = ('Masivo', 'Personal Pay', 'Soporte')
ESTADOS_PROFORMA_PERSONAL = ('Proyectada', 'Definitiva')
FDV_PROFORMA_SOPORTE_CAT = 'PROFORMA PERSONAL - CAT'
HOJAS_PROFORMA_SOPORTE = {
    'cat proyectado': 'Proyectada',
    'cat proyectada': 'Proyectada',
    'definitivo cat': 'Definitiva',
    'definitiva cat': 'Definitiva',
    'cat definitiva': 'Definitiva',
    'cat definitivo': 'Definitiva',
}


def error_carga_proforma(causa, correccion, detalles=None, status=400):
    detalles = [str(detalle) for detalle in (detalles or []) if detalle]
    return jsonify({
        'success': False,
        'errores': detalles or [causa],
        'diagnostico': {
            'causa': causa,
            'correccion': correccion,
            'detalles': detalles[:30],
            'total_detalles': len(detalles),
        },
    }), status


def periodo_proforma(valor):
    if isinstance(valor, (datetime, date)):
        return valor.strftime('%Y%m')
    elif isinstance(valor, (int, float)) and not isinstance(valor, bool):
        texto = str(int(valor))
    else:
        original = normalizar_header(valor)
        texto = re.sub(r'\D', '', original)
        meses = {
            'ene': 1, 'enero': 1, 'feb': 2, 'febrero': 2, 'mar': 3, 'marzo': 3,
            'abr': 4, 'abril': 4, 'may': 5, 'mayo': 5, 'jun': 6, 'junio': 6,
            'jul': 7, 'julio': 7, 'ago': 8, 'agosto': 8, 'sep': 9, 'sept': 9,
            'septiembre': 9, 'oct': 10, 'octubre': 10, 'nov': 11,
            'noviembre': 11, 'dic': 12, 'diciembre': 12,
        }
        coincidencia = re.search(r'([a-z]+)\D*(\d{2,4})', original)
        if coincidencia and coincidencia.group(1) in meses:
            anio = int(coincidencia.group(2))
            anio += 2000 if anio < 100 else 0
            return f'{anio:04d}{meses[coincidencia.group(1)]:02d}'
    if re.fullmatch(r'\d{6}', texto) and 1 <= int(texto[4:]) <= 12:
        periodo = texto
    elif re.fullmatch(r'\d{6}', texto) and 1 <= int(texto[:2]) <= 12:
        periodo = f'{texto[2:]}{texto[:2]}'
    else:
        return None
    try:
        datetime.strptime(periodo, '%Y%m')
    except ValueError:
        return None
    return periodo


def normalizar_encabezado_proforma(valor):
    return re.sub(r'[^a-z0-9]+', ' ', normalizar_header(valor)).strip()


def tipo_proforma_desde_negocio(negocio):
    clave = normalizar_header(negocio)
    if 'soporte' in clave:
        return 'Soporte'
    if clave == 'pay' or 'personal pay' in clave:
        return 'Personal Pay'
    if 'masivo' in clave or 'cable' in clave:
        return 'Masivo'
    return None


def porcentaje_proforma_excel(celda):
    valor = parse_numero(celda.value)
    return valor * 100 if '%' in str(celda.number_format or '') else valor


def numero_proforma_soporte(celda, *, porcentaje=False, opcional=False):
    if celda.value in (None, '') and opcional:
        return 0.0
    try:
        if celda.value in (None, '') or celda.data_type == 'e' or isinstance(celda.value, bool):
            raise ValueError
        valor = porcentaje_proforma_excel(celda) if porcentaje else parse_numero(celda.value)
        if not math.isfinite(valor):
            raise ValueError
        return valor
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f'La celda {celda.coordinate} debe contener un valor numérico.') from None


def leer_proforma_soporte_cat(hoja, estado):
    """Convierte el detalle por campaña de la hoja CAT a filas de Proforma."""
    definitiva = estado == 'Definitiva'
    columna_horas = 4 if definitiva else 3
    columna_importe = columna_horas + 2
    prefijo_horas = 'horas netas ' if definitiva else 'horas logueadas '
    periodo = None
    total_excel = None
    dentro_soporte = False
    segmento = None
    filas_campania = []
    claves_archivo = set()
    entradas = []
    cierre_secciones = {'ajustes', 'capacitaciones', 'penalidad control ajustes'}

    for fila in hoja.iter_rows(min_col=2, max_col=columna_importe):
        etiqueta = normalizar_header(fila[0].value)
        if not dentro_soporte:
            etiqueta_periodo = etiqueta.partition('|')[0].strip()
            if etiqueta == 'soporte':
                if not periodo:
                    raise ValueError('No se encontró un período válido en el encabezado de la hoja CAT.')
                dentro_soporte = True
            elif re.fullmatch(r'[a-z]+\s+\d{4}', etiqueta_periodo):
                periodo = periodo_proforma(etiqueta_periodo) or periodo
            elif any(normalizar_header(celda.value).startswith('total a facturar') for celda in fila[:2]):
                total_excel = numero_proforma_soporte(fila[-1])
            continue
        if etiqueta in cierre_secciones:
            break
        if not etiqueta:
            continue

        if etiqueta.startswith(prefijo_horas):
            if not segmento:
                raise ValueError(f'Fila {fila[0].row}: se encontraron horas sin nombre de campaña.')
            tipo = etiqueta[len(prefijo_horas):]
            if not tipo.startswith(('normal', 'diurn', 'nocturn', 'feriad')):
                raise ValueError(f'Fila {fila[0].row}: tipo de hora “{tipo}” no reconocido.')
            tipo_hora = tipo_hora_seguimiento(tipo)
            clave = (normalizar_header(segmento), tipo_hora)
            if clave in claves_archivo:
                raise ValueError(f'Fila {fila[0].row}: el tipo de hora “{tipo_hora}” se repite para “{segmento}”.')
            claves_archivo.add(clave)
            horas, precio, monto_fijo = (numero_proforma_soporte(celda) for celda in fila[-3:])
            entrada = {
                'tipo_proforma': 'Soporte', 'estado_proforma': estado,
                'fdv': FDV_PROFORMA_SOPORTE_CAT, 'periodo': periodo, 'negocio': 'SOPORTE',
                'sitio_proveedor': 'CAT', 'segmento': segmento, 'subsitio': None, 'tipo_hora': tipo_hora,
                'total_horas': horas, 'precio': precio, 'monto_fijo': monto_fijo,
                'porcentaje_bono_kpi_vs': 0, 'monto_variable_kpi_vs': 0,
                'porcentaje_bono_ac': 0, 'monto_variable_ac': 0,
                'monto_variable': 0, 'total_proyeccion': monto_fijo,
                'bono_porcentaje_total': 0, '_fila_excel': fila[0].row,
            }
            filas_campania.append(entrada)
            entradas.append(entrada)
        elif etiqueta.startswith('bonificacion kpi'):
            porcentaje = numero_proforma_soporte(fila[-3], porcentaje=True, opcional=True)
            monto = numero_proforma_soporte(fila[-1])
            base = math.fsum(item['monto_fijo'] for item in filas_campania)
            if not filas_campania or (monto and not base):
                raise ValueError(f'Fila {fila[0].row}: el bono KPI no tiene un detalle de horas al que asignarse.')
            for item in filas_campania:
                bono = monto * (item['monto_fijo'] / base) if base else 0
                item.update(
                    porcentaje_bono_kpi_vs=porcentaje, monto_variable_kpi_vs=bono,
                    monto_variable=bono, total_proyeccion=item['monto_fijo'] + bono,
                    bono_porcentaje_total=porcentaje,
                )
        elif not etiqueta.startswith(('horas ', 'penalidad', 'total')) and all(
            celda.value in (None, '') for celda in fila[1:]
        ):
            segmento = str(fila[0].value).strip()
            filas_campania = []

    if not entradas:
        raise ValueError('No se encontraron filas facturables dentro de la sección SOPORTE.')
    if total_excel is None:
        raise ValueError('No se encontró el total a facturar sin IVA de la Proforma.')
    total_importado = math.fsum(item['total_proyeccion'] for item in entradas)
    if not math.isclose(total_importado, total_excel, rel_tol=0, abs_tol=0.01):
        raise ValueError(
            f'El detalle de horas y bonos suma {total_importado:.2f}, pero el total a facturar '
            f'sin IVA es {total_excel:.2f}. Revise si hay celdas o conceptos adicionales en ese total.'
        )
    return entradas


@main_bp.route('/api/proforma-personal', methods=['GET'])
@login_requerido
def api_proforma_personal():
    periodo = periodo_proforma(request.args.get('periodo')) if request.args.get('periodo') else None
    tipo_proforma = str(request.args.get('tipo_proforma') or '').strip()
    query = ProformaPersonal.query
    if periodo:
        query = query.filter_by(periodo=periodo)
    if tipo_proforma in TIPOS_PROFORMA_PERSONAL:
        query = query.filter_by(tipo_proforma=tipo_proforma)
    registros = query.order_by(
        ProformaPersonal.periodo.desc(), ProformaPersonal.tipo_proforma, ProformaPersonal.segmento,
        ProformaPersonal.tipo_hora, ProformaPersonal.id,
    ).all()
    periodos = [fila[0] for fila in db.session.query(ProformaPersonal.periodo).distinct().order_by(ProformaPersonal.periodo.desc()).all()]
    movimientos = HistorialCambio.query.filter_by(
        entidad='proforma_personal', accion='importacion',
    ).order_by(HistorialCambio.creado_en.desc(), HistorialCambio.id.desc()).all()
    importaciones = []
    for movimiento in movimientos:
        valores_antes = lista_snapshots_historial(movimiento._json(movimiento.antes) or {})
        valores_despues = lista_snapshots_historial(movimiento._json(movimiento.despues) or {})
        lote_referencia = next((fila for fila in valores_despues + valores_antes if fila), {})
        es_lote_tipificado = bool(lote_referencia.get('tipo_proforma'))
        ids_antes = {fila.get('id') for fila in valores_antes if fila and fila.get('id')}
        ids_despues = {fila.get('id') for fila in valores_despues if fila and fila.get('id')}
        archivo_origen = next((fila.get('archivo_origen') for fila in valores_despues if fila and fila.get('archivo_origen')), '')
        importaciones.append({
            'id': movimiento.id,
            'archivo': archivo_origen,
            'tipo_proforma': lote_referencia.get('tipo_proforma') or 'Masivo',
            'estado_proforma': lote_referencia.get('estado_proforma') or 'Proyectada',
            'periodos': [valor for valor in str(movimiento.entidad_id or '').split(',') if valor],
            'filas': len(valores_despues),
            'creadas': len(ids_despues - ids_antes) if es_lote_tipificado else sum(1 for fila in valores_antes if not fila),
            'actualizadas': len(ids_despues & ids_antes) if es_lote_tipificado else sum(1 for fila in valores_antes if fila),
            'eliminadas': len(ids_antes - ids_despues) if es_lote_tipificado else 0,
            'usuario': movimiento.usuario_nombre or movimiento.usuario_email or 'Usuario',
            'fecha': movimiento.creado_en.isoformat() if movimiento.creado_en else None,
            'deshecha': historial_movimiento_deshace(movimiento.id),
        })
    return jsonify({
        'success': True,
        'periodos': periodos,
        'tipos_proforma': list(TIPOS_PROFORMA_PERSONAL),
        'proformas': [registro.to_dict() for registro in registros],
        'importaciones': importaciones,
    })


@main_bp.route('/api/proforma-personal/template', methods=['GET'])
@login_requerido
def api_template_proforma_personal():
    """Plantilla con la misma hoja y columnas A:P de la Proforma Personal."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    libro = Workbook()
    hoja = libro.active
    hoja.title = 'PIC_PROF_PAGO_CAT'
    hoja.merge_cells('A2:O2')
    hoja['A2'] = 'PROYECCION'
    hoja['A2'].font = Font(bold=True, color='FFFFFF', size=12)
    hoja['A2'].fill = PatternFill('solid', fgColor='1F4E78')
    hoja['A2'].alignment = Alignment(horizontal='center')
    hoja['P2'] = '=SUM(P4:P1000)'
    hoja['P2'].font = Font(bold=True, color='FFFFFF')
    hoja['P2'].fill = PatternFill('solid', fgColor='1F4E78')
    hoja['P2'].number_format = '$ #,##0.00'

    borde = Border(
        left=Side(style='thin', color='9EADBA'), right=Side(style='thin', color='9EADBA'),
        top=Side(style='thin', color='9EADBA'), bottom=Side(style='thin', color='9EADBA'),
    )
    for columna, encabezado in enumerate(ENCABEZADOS_PROFORMA_PERSONAL, start=1):
        celda = hoja.cell(3, columna, encabezado)
        celda.font = Font(bold=True, color='FFFFFF')
        celda.fill = PatternFill('solid', fgColor='4472C4')
        celda.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        celda.border = borde
    anchos = [30, 12, 16, 20, 38, 24, 16, 14, 16, 18, 26, 22, 23, 20, 20, 22]
    for columna, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[get_column_letter(columna)].width = ancho
    for fila in range(4, 1001):
        hoja.cell(fila, 8).number_format = '#,##0.00'
        for columna in (9, 10, 12, 14, 15, 16):
            hoja.cell(fila, columna).number_format = '$ #,##0.00'
        # En K y M se ingresa 5 para 5% y 0,5 para 0,5%, tal como el archivo de referencia.
        hoja.cell(fila, 11).number_format = '0.00'
        hoja.cell(fila, 13).number_format = '0.00'
    hoja.freeze_panes = 'A4'
    hoja.auto_filter.ref = 'A3:P1000'
    hoja.row_dimensions[3].height = 34
    salida = io.BytesIO()
    libro.save(salida)
    salida.seek(0)
    return send_file(
        salida,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='Template_Proforma_Personal.xlsx',
    )


def leer_proforma_personal_tabular(hoja, hoja_formulas, tipo_proforma, estado_proforma):
    fila_encabezado = None
    encabezados_esperados = [
        {normalizar_encabezado_proforma(valor)} for valor in ENCABEZADOS_PROFORMA_PERSONAL
    ]
    encabezados_esperados[10].add('bono kpi vs')
    encabezados_esperados[12].add('bono ac')
    encabezados_esperados[14].add('monto variable total')
    for numero in range(1, min(hoja.max_row, 20) + 1):
        encontrados = tuple(normalizar_encabezado_proforma(hoja.cell(numero, columna).value) for columna in range(1, 17))
        if all(encontrado in aceptados for encontrado, aceptados in zip(encontrados, encabezados_esperados)):
            fila_encabezado = numero
            break
    if fila_encabezado is None:
        mejor_fila = None
        mejor_coincidencias = -1
        mejor_encontrados = ()
        for numero in range(1, min(hoja.max_row, 20) + 1):
            encontrados = tuple(normalizar_encabezado_proforma(hoja.cell(numero, columna).value) for columna in range(1, 17))
            coincidencias = sum(
                encontrado in aceptados for encontrado, aceptados in zip(encontrados, encabezados_esperados)
            )
            if coincidencias > mejor_coincidencias:
                mejor_fila, mejor_coincidencias, mejor_encontrados = numero, coincidencias, encontrados
        diferencias = []
        if mejor_fila and mejor_coincidencias > 0:
            for indice, (encontrado, aceptados) in enumerate(zip(mejor_encontrados, encabezados_esperados), start=1):
                if encontrado not in aceptados:
                    esperado = ENCABEZADOS_PROFORMA_PERSONAL[indice - 1]
                    diferencias.append(
                        f'Fila {mejor_fila}, columna {chr(64 + indice)}: se esperaba “{esperado}” y se encontró “{encontrado or "vacío"}”.'
                    )
        return None, error_carga_proforma(
            'No se encontró una cabecera válida con las 16 columnas requeridas de A a P.',
            'Use la plantilla descargable y mantenga los encabezados desde FDV hasta TOTAL_PROYECCION en el mismo orden.',
            diferencias,
        )

    errores = []
    entradas = []
    claves_archivo = {}
    filas_formulas = hoja_formulas.iter_rows(min_row=fila_encabezado + 1, max_row=hoja.max_row, max_col=16)
    for numero, celdas_formula in enumerate(filas_formulas, start=fila_encabezado + 1):
        celdas = [hoja.cell(numero, columna) for columna in range(1, 17)]
        # openpyxl no calcula fórmulas. Si Excel no guardó el resultado, no se
        # puede interpretar un importe desconocido como un cero válido.
        formulas_sin_valor = [
            f'{chr(65 + indice)} ({ENCABEZADOS_PROFORMA_PERSONAL[indice]})'
            for indice in range(7, 16)
            if celdas_formula[indice].data_type == 'f' and celdas[indice].value is None
        ] if any(celda.value not in (None, '') for celda in celdas[:7]) else []
        if formulas_sin_valor:
            errores.append(
                f'Fila {numero}: las fórmulas de {", ".join(formulas_sin_valor)} no tienen un resultado numérico guardado. '
                'Abra el archivo en Excel, recalcule y guarde; si una fórmula debe quedar vacía, ingrese cero.'
            )
            continue
        if not any(celda.value not in (None, '') for celda in celdas):
            continue
        # Las proformas suelen incluir renglones descriptivos o servicios sin
        # carga. Se omiten sólo cuando H:P está completamente vacío; un cero
        # explícito sigue siendo una fila válida.
        if all(celda.value in (None, '') for celda in celdas[7:16]):
            continue
        fdv = str(celdas[0].value or '').strip()
        periodo = periodo_proforma(celdas[1].value)
        negocio = str(celdas[2].value or '').strip()
        sitio = str(celdas[3].value or '').strip()
        segmento = str(celdas[4].value or '').strip()
        subsitio = str(celdas[5].value or '').strip() or None
        tipo_hora = str(celdas[6].value or '').strip()
        faltantes = [nombre for nombre, valor in (
            ('FDV', fdv), ('NEGOCIO', negocio),
            ('SITIO_PROVEEDOR', sitio), ('SEGMENTO', segmento), ('TIPO_HORA', tipo_hora),
        ) if not valor]
        if not periodo:
            valor_periodo = celdas[1].value
            errores.append(
                f'Fila {numero}, columna B (PERIODO): “{valor_periodo if valor_periodo not in (None, "") else "vacío"}” no es válido. '
                'Use AAAAMM, por ejemplo 202609, o una fecha válida.'
            )
        if faltantes:
            errores.append(
                f'Fila {numero}: faltan {", ".join(faltantes)}. Complete esas celdas obligatorias y vuelva a cargar.'
            )
        if faltantes or not periodo:
            continue
        nombres_numericos = ENCABEZADOS_PROFORMA_PERSONAL[7:16]
        valores_numericos = []
        invalidos = []
        for indice, (nombre, celda) in enumerate(zip(nombres_numericos, celdas[7:16]), start=8):
            try:
                valor = porcentaje_proforma_excel(celda) if indice in (11, 13) else parse_numero(celda.value)
                if not math.isfinite(float(valor)):
                    raise ValueError
                valores_numericos.append(valor)
            except (TypeError, ValueError, OverflowError):
                invalidos.append(
                    f'{chr(64 + indice)} ({nombre}) = “{celda.value if celda.value not in (None, "") else "vacío"}”'
                )
        if invalidos:
            errores.append(
                f'Fila {numero}: valores numéricos inválidos en {"; ".join(invalidos)}. '
                'Ingrese números, sin texto; puede usar coma o punto decimal y porcentajes como 5 o 0,5.'
            )
            continue
        (
            total_horas, precio, monto_fijo, porcentaje_kpi, monto_kpi,
            porcentaje_ac, monto_ac, monto_variable, total_proyeccion,
        ) = valores_numericos
        clave = tuple(normalizar_header(valor) for valor in (fdv, periodo, negocio, sitio, segmento, subsitio or '', tipo_hora))
        if clave in claves_archivo:
            errores.append(
                f'Fila {numero}: repite la misma combinación de la fila {claves_archivo[clave]} '
                f'({periodo} / {segmento} / {tipo_hora}). Elimine la fila duplicada o diferencie FDV, negocio, sitio o subsitio.'
            )
            continue
        claves_archivo[clave] = numero
        entradas.append({
            'tipo_proforma': tipo_proforma,
            'estado_proforma': estado_proforma,
            'fdv': fdv, 'periodo': periodo, 'negocio': negocio, 'sitio_proveedor': sitio,
            'segmento': segmento, 'subsitio': subsitio, 'tipo_hora': tipo_hora,
            'total_horas': total_horas, 'precio': precio, 'monto_fijo': monto_fijo,
            'porcentaje_bono_kpi_vs': porcentaje_kpi, 'monto_variable_kpi_vs': monto_kpi,
            'porcentaje_bono_ac': porcentaje_ac, 'monto_variable_ac': monto_ac,
            'monto_variable': monto_variable, 'total_proyeccion': total_proyeccion,
            'bono_porcentaje_total': porcentaje_kpi + porcentaje_ac,
            '_fila_excel': numero,
        })
    if errores:
        return None, error_carga_proforma(
            f'Hay {len(errores)} problema(s) en las filas de la Proforma.',
            'Corrija las filas indicadas en el Excel y vuelva a importarlo. No se guardó ningún registro.',
            errores,
        )
    if not entradas:
        return None, error_carga_proforma(
            'No se encontraron filas de datos debajo del encabezado.',
            'Complete al menos una fila desde la columna A hasta la P. Las filas con H:P totalmente vacías se ignoran.',
        )
    return entradas, None


@main_bp.route('/api/proforma-personal/importar', methods=['POST'])
@carga_requerida
def api_importar_proforma_personal():
    tipo_proforma = str(request.form.get('tipo_proforma') or '').strip()
    estado_proforma = str(request.form.get('estado_proforma') or '').strip()
    if tipo_proforma not in TIPOS_PROFORMA_PERSONAL:
        return error_carga_proforma(
            'No se indicó qué tipo de Proforma se está cargando.',
            'Seleccione Masivo, Personal Pay o Soporte y vuelva a intentar.',
        )
    if estado_proforma not in ESTADOS_PROFORMA_PERSONAL:
        return error_carga_proforma(
            'No se indicó si la Proforma es Proyectada o Definitiva.',
            'Seleccione Proyectada o Definitiva antes de importar el archivo.',
        )
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename:
        return error_carga_proforma(
            'No se recibió ningún archivo.',
            'Seleccione el Excel de la Proforma y vuelva a presionar Importar.',
        )
    if not archivo.filename.lower().endswith('.xlsx'):
        return error_carga_proforma(
            f'El archivo “{archivo.filename}” no tiene formato .xlsx.',
            'Abra el archivo en Excel y guárdelo como Libro de Excel (.xlsx). No use .xls, .csv ni PDF.',
        )
    contenido = archivo.read()
    if not contenido:
        return error_carga_proforma(
            'El archivo seleccionado está vacío.',
            'Vuelva a exportar o guardar la Proforma y compruebe que el archivo contenga datos.',
        )
    if len(contenido) > 20 * 1024 * 1024:
        return error_carga_proforma(
            f'El archivo pesa {len(contenido) / (1024 * 1024):.1f} MB y el máximo permitido es 20 MB.',
            'Quite imágenes, hojas o formatos innecesarios, guarde nuevamente el .xlsx y vuelva a cargarlo.',
        )
    try:
        from openpyxl import load_workbook
        libro = load_workbook(io.BytesIO(contenido), data_only=True, read_only=False)
        hoja = libro[libro.sheetnames[0]]
    except Exception:
        return error_carga_proforma(
            'El archivo no se pudo abrir como un libro de Excel válido.',
            'Compruebe que no esté dañado ni protegido con contraseña. Ábralo en Excel, use Guardar como .xlsx y vuelva a cargarlo.',
        )

    hojas_soporte = {
        HOJAS_PROFORMA_SOPORTE[nombre]: libro[nombre_original]
        for nombre_original in libro.sheetnames
        if (nombre := normalizar_header(nombre_original)) in HOJAS_PROFORMA_SOPORTE
    }
    if tipo_proforma == 'Soporte' and estado_proforma == 'Definitiva' and estado_proforma not in hojas_soporte:
        # Algunos libros cambian el nombre de la pestaña, pero conservan el
        # encabezado CAT y el período marcado como definitivo en la columna B.
        candidatas = []
        for candidata in libro.worksheets:
            etiquetas = {
                normalizar_encabezado_proforma(valor)
                for (valor,) in candidata.iter_rows(min_col=2, max_col=2, max_row=30, values_only=True)
            }
            if 'proforma personal cat' in etiquetas and any(
                re.fullmatch(r'[a-z]+ \d{4} definitiv[oa]', etiqueta) for etiqueta in etiquetas
            ):
                candidatas.append(candidata)
        if len(candidatas) > 1:
            return error_carga_proforma(
                'Hay varias hojas CAT con encabezado de definitiva.',
                'Identifique la hoja que corresponde al cierre con el nombre Definitivo CAT.',
                [hoja.title for hoja in candidatas],
            )
        if candidatas:
            hojas_soporte[estado_proforma] = candidatas[0]
    if hojas_soporte:
        if tipo_proforma != 'Soporte':
            return error_carga_proforma(
                f'Se seleccionó “{tipo_proforma}”, pero el Excel tiene el formato nativo de Soporte.',
                'Seleccione Soporte y el estado correspondiente para importar este archivo.',
            )
        hoja_soporte = hojas_soporte.get(estado_proforma)
        if hoja_soporte is None:
            return error_carga_proforma(
                f'El Excel no contiene la pestaña CAT correspondiente a “{estado_proforma}”.',
                'Cambie el estado seleccionado o cargue el archivo que corresponde a ese estado.',
                [f'Pestañas CAT encontradas: {", ".join(hoja.title.strip() for hoja in hojas_soporte.values())}.'],
            )
        try:
            entradas = leer_proforma_soporte_cat(hoja_soporte, estado_proforma)
        except ValueError as error:
            return error_carga_proforma(
                f'No se pudo leer la Proforma de Soporte en la hoja “{hoja_soporte.title.strip()}”.',
                'Revise los valores indicados en la hoja CAT original y vuelva a cargarla.',
                [error],
            )
    else:
        try:
            with io.BytesIO(contenido) as excel_formulas:
                libro_formulas = load_workbook(excel_formulas, data_only=False, read_only=True)
                try:
                    hoja_formulas = libro_formulas[hoja.title]
                    entradas, error = leer_proforma_personal_tabular(hoja, hoja_formulas, tipo_proforma, estado_proforma)
                finally:
                    libro_formulas.close()
        except (KeyError, OSError, ValueError):
            return error_carga_proforma(
                'No se pudieron leer las fórmulas del Excel.',
                'Abra el archivo en Excel, guárdelo nuevamente como .xlsx y vuelva a cargarlo.',
            )
        if error is not None:
            return error

    filas_por_tipo = defaultdict(list)
    for entrada in entradas:
        detectado = tipo_proforma_desde_negocio(entrada['negocio'])
        if detectado:
            filas_por_tipo[detectado].append(entrada['_fila_excel'])
    tipos_detectados = set(filas_por_tipo)
    if len(tipos_detectados) > 1:
        detalles = [
            f'{tipo}: fila(s) {", ".join(map(str, filas))}'
            for tipo, filas in sorted(filas_por_tipo.items())
        ]
        return error_carga_proforma(
            f'El archivo mezcla tipos de Proforma: {", ".join(sorted(tipos_detectados))}.',
            'Separe cada tipo en un archivo distinto y cárguelo seleccionando el tipo correspondiente.',
            detalles,
        )
    if tipos_detectados and tipo_proforma not in tipos_detectados:
        detectado = next(iter(tipos_detectados))
        return error_carga_proforma(
            f'Se seleccionó “{tipo_proforma}”, pero la columna NEGOCIO identifica el archivo como “{detectado}”.',
            f'Cambie el selector a “{detectado}” o cargue el archivo que corresponde a “{tipo_proforma}”.',
            [f'Filas detectadas como {detectado}: {", ".join(map(str, filas_por_tipo[detectado]))}'],
        )

    periodos = sorted({entrada['periodo'] for entrada in entradas})
    existentes_lote = ProformaPersonal.query.filter(
        ProformaPersonal.tipo_proforma == tipo_proforma,
        ProformaPersonal.periodo.in_(periodos),
    ).all()
    if estado_proforma == 'Proyectada':
        periodos_definitivos = sorted({registro.periodo for registro in existentes_lote
                                       if registro.estado_proforma == 'Definitiva'})
        if periodos_definitivos:
            return error_carga_proforma(
                f'Ya existe una Proforma Definitiva de {tipo_proforma} para {", ".join(periodos_definitivos)}.',
                'La Proforma proyectada no puede reemplazar una definitiva. Para corregirla, cargue el archivo como Definitiva; para recuperar la versión anterior, revise Historial.',
                [f'Período con Proforma definitiva: {periodo}' for periodo in periodos_definitivos],
            )
    antes = [registro.to_dict() for registro in existentes_lote]
    grupos_previos_por_periodo = {}
    configuracion_previa = SeguimientoPersonalImportacion.query.order_by(
        SeguimientoPersonalImportacion.creado_en.desc(), SeguimientoPersonalImportacion.id.desc(),
    ).first()
    if estado_proforma == 'Definitiva' and configuracion_previa and existentes_lote:
        contenido_previo = aplicar_proformas_a_seguimiento(contenido_seguimiento_personal(configuracion_previa))
        for periodo_actual in periodos:
            filas_previas, _ = filas_dashboard_desde_seguimiento_personal(contenido_previo, periodo_actual, tipo_proforma)
            grupos_previos_por_periodo[periodo_actual] = sorted({fila['tipo_negocio'] for fila in filas_previas})
    def clave_proforma(registro):
        return tuple(normalizar_header(getattr(registro, campo) or '') for campo in (
            'fdv', 'periodo', 'negocio', 'sitio_proveedor', 'segmento', 'subsitio', 'tipo_hora',
        ))
    existentes_por_clave = {clave_proforma(registro): registro for registro in existentes_lote}
    guardadas = []
    creadas = 0
    actualizadas = 0
    for entrada in entradas:
        clave = tuple(normalizar_header(entrada.get(campo) or '') for campo in (
            'fdv', 'periodo', 'negocio', 'sitio_proveedor', 'segmento', 'subsitio', 'tipo_hora',
        ))
        existente = existentes_por_clave.pop(clave, None)
        if existente:
            actualizadas += 1
        else:
            existente = ProformaPersonal()
            db.session.add(existente)
            creadas += 1
        for campo, valor in entrada.items():
            if campo.startswith('_'):
                continue
            setattr(existente, campo, valor)
        existente.archivo_origen = archivo.filename[:255]
        guardadas.append(existente)
    eliminadas = len(existentes_por_clave)
    for existente in existentes_por_clave.values():
        db.session.delete(existente)
    try:
        db.session.flush()
        limpiar_seguimiento_al_deshacer_proforma(antes + [registro.to_dict() for registro in guardadas])
        if estado_proforma == 'Definitiva':
            for periodo_actual in periodos:
                proformas_definitivas = ProformaPersonal.query.filter_by(
                    periodo=periodo_actual, estado_proforma='Definitiva',
                ).all()
                for importacion_seguimiento in SeguimientoPersonalImportacion.query.all():
                    contenido_seguimiento = contenido_seguimiento_personal(importacion_seguimiento)
                    cierres_periodo = [
                        item for item in reversed(contenido_seguimiento.get('cierres_trafico_importados') or [])
                        if str(item.get('periodo') or '') == periodo_actual
                        and item.get('tipo_proforma') in (None, '', tipo_proforma)
                    ]
                    claves_proforma = {
                        (normalizar_header(item.segmento), normalizar_header(tipo_hora_seguimiento(item.tipo_hora)))
                        for item in proformas_definitivas if item.tipo_proforma == tipo_proforma
                    }
                    cierre_guardado = next((item for item in cierres_periodo if item.get('tipo_proforma') == tipo_proforma), None)
                    if not cierre_guardado:
                        cierre_guardado = next((item for item in cierres_periodo if claves_proforma.intersection({
                            (normalizar_header(detalle.get('campania')), normalizar_header(detalle.get('tipo_vh')))
                            for detalle in item.get('detalle') or []
                        })), None)
                    if not cierre_guardado:
                        continue
                    tipo_cierre = cierre_guardado.get('tipo_proforma')
                    if tipo_cierre and tipo_cierre != tipo_proforma:
                        continue
                    if not tipo_cierre:
                        claves_cierre = {
                            (normalizar_header(item.get('campania')), normalizar_header(item.get('tipo_vh')))
                            for item in cierre_guardado.get('detalle') or []
                        }
                        claves_proforma = {
                            (normalizar_header(item.segmento), normalizar_header(tipo_hora_seguimiento(item.tipo_hora)))
                            for item in proformas_definitivas if item.tipo_proforma == tipo_proforma
                        }
                        # Un cierre aún sin asociar puede pertenecer a otro tipo.
                        # Se conserva pendiente hasta encontrar su Proforma.
                        if not claves_cierre.intersection(claves_proforma):
                            continue
                    _, posteriores_cierre, _, errores_cierre = aplicar_cierre_guardado_personal(
                        contenido_seguimiento, cierre_guardado,
                        [item for item in proformas_definitivas if item.tipo_proforma == tipo_proforma],
                    )
                    if errores_cierre:
                        db.session.rollback()
                        return error_carga_proforma(
                            f'La Proforma Definitiva de {periodo_actual[4:]}/{periodo_actual[:4]} no coincide con el cierre de tráfico ya cargado.',
                            'Corrija los nombres indicados en la Proforma o reemplace el cierre de tráfico y vuelva a importar.',
                            errores_cierre,
                        )
                    if posteriores_cierre:
                        importacion_seguimiento.contenido_hojas = zlib.compress(
                            json.dumps(contenido_seguimiento, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 9,
                        )
        movimiento_proforma = registrar_historial(
            'importacion', 'proforma_personal', ','.join(periodos),
            f'Proforma {tipo_proforma} {estado_proforma} “{archivo.filename[:120]}”: {creadas} nueva(s), {actualizadas} actualizada(s), {eliminadas} reemplazada(s)',
            antes={'proformas': antes},
            despues={'proformas': [registro.to_dict() for registro in guardadas],
                     'grupos_dashboard_previos': grupos_previos_por_periodo},
        )
        db.session.flush()
        actualizaciones_dashboard = []
        if estado_proforma == 'Definitiva':
            configuracion = SeguimientoPersonalImportacion.query.order_by(
                SeguimientoPersonalImportacion.creado_en.desc(), SeguimientoPersonalImportacion.id.desc(),
            ).first()
            for periodo_actual in periodos:
                actualizaciones_dashboard.append(sincronizar_proforma_definitiva_dashboard(
                    configuracion, periodo_actual, tipo_proforma, movimiento_proforma.id,
                ))
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception('No se pudo guardar la Proforma %s', archivo.filename)
        return error_carga_proforma(
            'El Excel pasó las validaciones, pero la base no pudo guardar la importación.',
            'No se modificó ningún dato. Vuelva a intentar; si el error continúa, informe el nombre del archivo al administrador.',
        )
    seguimiento_configurado = SeguimientoPersonalImportacion.query.first() is not None
    return jsonify({
        'success': True,
        'mensaje': (
            f'Proforma {tipo_proforma} {estado_proforma} importada para {", ".join(periodos)}: '
            f'{creadas} nueva(s), {actualizadas} actualizada(s) y {eliminadas} anterior(es) eliminada(s). '
            + ('Las hojas de seguimiento se recalcularon automáticamente.' if seguimiento_configurado else 'Cargue una vez la configuración inicial del seguimiento para habilitar los cálculos encadenados.')
            + (' Dashboard: ' + '; '.join(
                f'{item["periodo"]} actualizado' if item['estado'] == 'actualizado' else
                f'{item["periodo"]} pendiente: {" | ".join(item["errores"][:3])}'
                for item in actualizaciones_dashboard
            ) + '.' if actualizaciones_dashboard else '')
        ),
        'tipo_proforma': tipo_proforma,
        'estado_proforma': estado_proforma,
        'creadas': creadas,
        'actualizadas': actualizadas,
        'eliminadas': eliminadas,
        'seguimiento_actualizado': seguimiento_configurado,
        'periodos': periodos,
        'dashboard': actualizaciones_dashboard,
        'proformas': [registro.to_dict() for registro in guardadas],
    })


HOJAS_SEGUIMIENTO_PERSONAL_BASE = {
    'base_objetivo_masivo': 'Base objetivo Masivo',
    'auxiliar_horas_plp_masivo': 'Auxiliar Horas PLP masivo',
    'precios': 'Precios',
    'aux': 'aux',
}


def hojas_seguimiento_personal():
    """Contrato de hojas del seguimiento, parametrizado por su año base."""
    year_base = str(current_app.config['PLP_BASE_YEAR'])
    return {**HOJAS_SEGUIMIENTO_PERSONAL_BASE, year_base: year_base}


def valor_celda_seguimiento(valor):
    if isinstance(valor, (datetime, date)):
        return {'valor': valor.isoformat(), 'tipo': 'fecha'}
    if isinstance(valor, float) and (math.isnan(valor) or math.isinf(valor)):
        return {'valor': None, 'tipo': 'numero'}
    return {'valor': valor, 'tipo': 'numero' if isinstance(valor, (int, float)) and not isinstance(valor, bool) else 'texto'}


def estilo_celda_seguimiento(celda):
    fill = celda.fill.fgColor.rgb if celda.fill and celda.fill.fgColor.type == 'rgb' else None
    color = celda.font.color.rgb if celda.font and celda.font.color and celda.font.color.type == 'rgb' else None
    return {
        'bold': bool(celda.font and celda.font.bold),
        'italic': bool(celda.font and celda.font.italic),
        'fill': fill[-6:] if fill and len(fill) >= 6 else None,
        'color': color[-6:] if color and len(color) >= 6 else None,
        'align': celda.alignment.horizontal if celda.alignment else None,
        'wrap': bool(celda.alignment and celda.alignment.wrap_text),
        'format': celda.number_format or 'General',
    }


def extraer_hoja_seguimiento(hoja_formulas, hoja_valores):
    ultima_fila = 1
    ultima_columna = 1
    formulas = 0
    referencias_rotas = []
    for fila in hoja_formulas.iter_rows():
        for celda in fila:
            if celda.value is None:
                continue
            ultima_fila = max(ultima_fila, celda.row)
            ultima_columna = max(ultima_columna, celda.column)
            if isinstance(celda.value, str) and celda.value.startswith('='):
                formulas += 1
                if '#REF!' in celda.value:
                    referencias_rotas.append(celda.coordinate)

    estilos = {}
    filas = []
    for numero_fila in range(1, ultima_fila + 1):
        fila_salida = []
        for numero_columna in range(1, ultima_columna + 1):
            celda_formula = hoja_formulas.cell(numero_fila, numero_columna)
            es_formula = isinstance(celda_formula.value, str) and celda_formula.value.startswith('=')
            valor = hoja_valores.cell(numero_fila, numero_columna).value if es_formula else celda_formula.value
            serializado = valor_celda_seguimiento(valor)
            dato = {'v': serializado['valor'], 't': serializado['tipo'], 's': str(celda_formula.style_id)}
            if es_formula:
                dato['f'] = celda_formula.value
            fila_salida.append(dato)
            clave_estilo = str(celda_formula.style_id)
            if clave_estilo not in estilos:
                estilos[clave_estilo] = estilo_celda_seguimiento(celda_formula)
        filas.append(fila_salida)

    return {
        'nombre': hoja_formulas.title,
        'filas': filas,
        'cantidad_filas': ultima_fila,
        'cantidad_columnas': ultima_columna,
        'cantidad_formulas': formulas,
        'referencias_rotas': referencias_rotas,
        'estilos': estilos,
        'anchos': {
            hoja_formulas.cell(1, columna).column_letter: hoja_formulas.column_dimensions[hoja_formulas.cell(1, columna).column_letter].width
            for columna in range(1, ultima_columna + 1)
        },
        'freeze': str(hoja_formulas.freeze_panes or ''),
    }


def contenido_seguimiento_personal(importacion):
    return json.loads(zlib.decompress(importacion.contenido_hojas).decode('utf-8'))


def celda_seguimiento_automatica(valor=None, formula=None, estilo='auto_text'):
    serializado = valor_celda_seguimiento(valor)
    celda = {'v': serializado['valor'], 't': serializado['tipo'], 's': estilo}
    if formula:
        celda['f'] = formula
    return celda


def estilos_automaticos_seguimiento(hoja):
    hoja.setdefault('estilos', {}).update({
        'auto_text': {'bold': False, 'italic': False, 'fill': None, 'color': None, 'align': 'left', 'wrap': False, 'format': 'General'},
        'auto_number': {'bold': False, 'italic': False, 'fill': None, 'color': None, 'align': 'right', 'wrap': False, 'format': '#,##0.00'},
        'auto_money': {'bold': False, 'italic': False, 'fill': None, 'color': None, 'align': 'right', 'wrap': False, 'format': '$ #,##0.00'},
        'auto_percent': {'bold': False, 'italic': False, 'fill': None, 'color': None, 'align': 'right', 'wrap': False, 'format': '0.00%'},
        'auto_date': {'bold': False, 'italic': False, 'fill': None, 'color': None, 'align': 'center', 'wrap': False, 'format': 'mmm-yy'},
    })


def valor_fila_seguimiento(fila, indice, default=None):
    if indice >= len(fila):
        return default
    valor = fila[indice]
    return valor.get('v', default) if isinstance(valor, dict) else valor


def periodo_valor_seguimiento(valor):
    if isinstance(valor, str):
        coincidencia = re.match(r'^(\d{4})-(\d{2})', valor)
        if coincidencia:
            return f'{coincidencia.group(1)}{coincidencia.group(2)}'
    return periodo_proforma(valor)


def periodos_definitivos_seguimiento(contenido):
    """Deriva los cierres históricos del estado guardado en la hoja anual."""
    year_base = str(current_app.config['PLP_BASE_YEAR'])
    hoja = (contenido.get('hojas') or {}).get(year_base) or {}
    periodos = {
        periodo_valor_seguimiento(valor_fila_seguimiento(fila, 2))
        for fila in hoja.get('filas', [])[1:]
        if normalizar_header(valor_fila_seguimiento(fila, 3)) == 'definitiva'
    }
    periodos.discard(None)
    return periodos


def tipo_hora_seguimiento(tipo):
    clave = normalizar_header(tipo)
    sufijo = ' II' if re.search(r'\bii\b|\b2\b', clave) else ''
    if 'feriad' in clave:
        return f'Feriados{sufijo}'
    if 'nocturn' in clave:
        return f'Nocturnas{sufijo}'
    if 'capac' in clave:
        return 'Capacitaciones'
    return f'Diurnas{sufijo}'


def actualizar_metadata_hoja_seguimiento(hoja):
    hoja['cantidad_filas'] = len(hoja.get('filas') or [])
    hoja['cantidad_formulas'] = sum(
        1 for fila in hoja.get('filas') or [] for celda in fila
        if isinstance(celda, dict) and celda.get('f')
    )


def grupo_proforma_personal(tipo_negocio, tipo_proforma=None, cliente=None):
    """Devuelve el nombre de grupo usado por el libro de seguimiento Personal."""
    clave_tipo = normalizar_header(tipo_negocio)
    clave_proforma = normalizar_header(tipo_proforma)
    clave_cliente = normalizar_header(cliente)
    if clave_tipo == 'smb' or clave_proforma == 'masivo' and 'smb' in clave_cliente:
        return 'Personal SMB'
    if clave_tipo.startswith('soporte') or clave_proforma == 'soporte':
        return 'Personal Soporte'
    if clave_tipo == 'personal pay' or clave_proforma == 'personal pay':
        return 'Personal PPAY'
    if clave_cliente.startswith('personal'):
        return normalizar_tipo_negocio_personal(cliente, tipo_negocio)
    return 'Personal CX'


def proforma_aux_personal(campania, proforma):
    if normalizar_header(campania) == 'customer open':
        return 'Personal CX'
    return 'Personal' if normalizar_header(proforma) == 'personal cx' else proforma


def clave_horas_auxiliar_personal(periodo, grupo, campania, tipo_vh):
    return '|'.join((
        periodo_valor_seguimiento(periodo) or str(periodo or '').strip(),
        normalizar_header(grupo), normalizar_header(campania), normalizar_header(tipo_vh),
    ))


def clave_cierre_auxiliar_personal(periodo, grupo, campania):
    return '|'.join((
        periodo_valor_seguimiento(periodo) or str(periodo or '').strip(),
        normalizar_header(grupo), normalizar_header(campania),
    ))


def jefes_site_disponibles_personal():
    filas = db.session.query(AsignacionComercial.jefe_site).filter(
        AsignacionComercial.activa.is_(True),
        db.func.lower(db.func.trim(AsignacionComercial.cliente)).like('personal%'),
    ).distinct()
    return sorted({jefe for (valor,) in filas if (jefe := normalizar_jefe_site(valor))})


def aplicar_proformas_a_seguimiento(contenido):
    proformas = ProformaPersonal.query.order_by(ProformaPersonal.periodo, ProformaPersonal.segmento, ProformaPersonal.tipo_hora).all()
    # Un mes administrado por Proformas no debe volver a los datos del Excel
    # inicial cuando se deshace su última importación.
    periodos_administrados = {item.periodo for item in proformas}
    campanias_activas = {normalizar_header(item.segmento) for item in proformas}
    campanias_administradas = set(campanias_activas)
    for movimiento in HistorialCambio.query.filter_by(entidad='proforma_personal', accion='importacion').all():
        for estado in (movimiento.antes, movimiento.despues):
            for fila in lista_snapshots_historial(movimiento._json(estado) or {}):
                if fila and fila.get('periodo'):
                    periodos_administrados.add(fila['periodo'])
                if fila and fila.get('segmento'):
                    campanias_administradas.add(normalizar_header(fila['segmento']))
    solo_aux = not periodos_administrados and not contenido.get('ajustes_auxiliar_horas')
    hojas = contenido.get('hojas') or {}
    year_base = str(current_app.config['PLP_BASE_YEAR'])
    requeridas = {'base_objetivo_masivo', 'auxiliar_horas_plp_masivo', 'precios', year_base, 'aux'}
    if not requeridas.issubset(hojas):
        return contenido

    periodos = periodos_administrados
    ajustes_auxiliar = contenido.get('ajustes_auxiliar_horas') or {}
    periodos_definitivos_auxiliar = periodos_definitivos_seguimiento(contenido)
    cierres_auxiliar = {
        clave_cierre_auxiliar_personal(item.get('periodo'), item.get('grupo'), item.get('campania'))
        for item in ajustes_auxiliar.values()
        if item.get('definitiva') is not None
    }
    cierres_por_proforma_definitiva = {
        clave_cierre_auxiliar_personal(item.periodo, item.negocio, item.segmento)
        for item in proformas
        if (item.estado_proforma or 'Proyectada') == 'Definitiva'
    }

    def es_cierre_auxiliar(periodo, grupo, campania):
        clave = clave_cierre_auxiliar_personal(periodo, grupo, campania)
        if periodo in periodos:
            return clave in cierres_por_proforma_definitiva
        return (
            periodo in periodos_definitivos_auxiliar
            or clave in cierres_auxiliar
        )
    meses_nombre = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre')
    fecha_periodo = lambda periodo: f'{periodo[:4]}-{periodo[4:]}-01T00:00:00'

    hoja_aux = hojas['aux']
    estilos_automaticos_seguimiento(hoja_aux)
    filas_aux_originales = hoja_aux.get('filas', [])
    hoja_aux['filas'] = filas_aux_originales[:1] + [
        fila for fila in filas_aux_originales[1:]
        if (
            normalizar_header(valor_fila_seguimiento(fila, 1)) not in campanias_administradas
            or normalizar_header(valor_fila_seguimiento(fila, 1)) in campanias_activas
        )
    ]
    ajustes_normalizacion = contenido.get('ajustes_aux_normalizacion') or {}
    asignaciones = AsignacionComercial.query.filter_by(activa=True).all()
    mapa_asignaciones = {}
    candidatos_aux = []
    for asignacion in asignaciones:
        if not normalizar_header(asignacion.cliente).startswith('personal'):
            continue
        for nombre in (asignacion.subcampania, asignacion.campania):
            if nombre:
                mapa_asignaciones.setdefault(normalizar_header(nombre), asignacion)
                if not solo_aux:
                    candidatos_aux.append((nombre, None, asignacion))
    mapa_aux = {}
    filas_aux_por_clave = {}
    for fila in hoja_aux.get('filas', [])[1:]:
        campania = valor_fila_seguimiento(fila, 1)
        if campania:
            clave = normalizar_header(campania)
            if clave in campanias_administradas and clave not in campanias_activas:
                continue
            tipo_negocio = valor_fila_seguimiento(fila, 4) or ''
            asignacion = mapa_asignaciones.get(clave)
            clasificacion = {
                'campania': campania,
                'segmento': valor_fila_seguimiento(fila, 2) or campania,
                'jefatura': (
                    normalizar_jefe_site(asignacion.jefe_site if asignacion else '')
                    or normalizar_jefe_site(valor_fila_seguimiento(fila, 3))
                    or ''
                ),
                'tipo_negocio': tipo_negocio,
                'proforma': normalizar_tipo_negocio_personal(
                    valor_fila_seguimiento(fila, 5) or 'Personal', tipo_negocio, campania,
                ),
                'backup': valor_fila_seguimiento(fila, 6) or valor_fila_seguimiento(fila, 2) or campania,
            }
            ajuste = ajustes_normalizacion.get(clave)
            if ajuste:
                for campo in ('segmento', 'jefatura', 'tipo_negocio', 'proforma', 'backup'):
                    if campo in ajuste:
                        if campo == 'jefatura' and asignacion and normalizar_jefe_site(asignacion.jefe_site) and not ajuste.get('jefatura_manual'):
                            continue
                        valor_ajuste = str(ajuste.get(campo) or '').strip()
                        clasificacion[campo] = (
                            normalizar_jefe_site(valor_ajuste) or ''
                            if campo == 'jefatura' else valor_ajuste
                        )
            mapa_aux.setdefault(clave, clasificacion)
            filas_aux_por_clave.setdefault(clave, []).append(fila)
    candidatos_aux.extend((item.segmento, item, mapa_asignaciones.get(normalizar_header(item.segmento))) for item in proformas)
    for nombre_origen, item, asignacion in candidatos_aux:
        clave = normalizar_header(nombre_origen)
        if clave in campanias_administradas and clave not in campanias_activas:
            continue
        if not clave or clave in mapa_aux:
            continue
        tipo_negocio = (asignacion.tipo_negocio if asignacion else None) or (item.negocio if item else '')
        tipo_proforma = item.tipo_proforma if item else None
        cliente = asignacion.cliente if asignacion else None
        segmento = (asignacion.subcampania or asignacion.campania) if asignacion else nombre_origen
        clasificacion = {
            'campania': nombre_origen,
            'segmento': segmento,
            'tipo_negocio': tipo_negocio,
            'proforma': grupo_proforma_personal(tipo_negocio, tipo_proforma, cliente),
            'backup': segmento,
        }
        clasificacion['jefatura'] = (
            normalizar_jefe_site(asignacion.jefe_site if asignacion else '')
            or ''
        )
        ajuste = ajustes_normalizacion.get(clave)
        if ajuste:
            for campo in ('segmento', 'jefatura', 'tipo_negocio', 'proforma', 'backup'):
                if campo in ajuste:
                    if campo == 'jefatura' and asignacion and normalizar_jefe_site(asignacion.jefe_site) and not ajuste.get('jefatura_manual'):
                        continue
                    valor_ajuste = str(ajuste.get(campo) or '').strip()
                    clasificacion[campo] = (
                        normalizar_jefe_site(valor_ajuste) or ''
                        if campo == 'jefatura' else valor_ajuste
                    )
        mapa_aux[clave] = clasificacion
        nueva = [celda_seguimiento_automatica() for _ in range(hoja_aux['cantidad_columnas'])]
        for indice, valor in enumerate((None, clasificacion['campania'], clasificacion['segmento'], clasificacion['jefatura'], clasificacion['tipo_negocio'], clasificacion['proforma'], clasificacion['backup'])):
            nueva[indice] = celda_seguimiento_automatica(valor)
        if clave in campanias_activas:
            revisado = ajuste and ajuste.get('segmento') and ajuste.get('segmento_revisado', True)
            nueva[1]['segmento_pendiente'] = not (revisado or asignacion)
        hoja_aux['filas'].append(nueva)
        filas_aux_por_clave.setdefault(clave, []).append(nueva)

    # Aux es la fuente visible y persistente de normalizacion. La misma
    # correspondencia se refleja en todas las variantes repetidas del archivo.
    for clave, clasificacion in mapa_aux.items():
        clasificacion['proforma'] = proforma_aux_personal(clave, clasificacion['proforma'])
        for fila in filas_aux_por_clave.get(clave, []):
            if clave not in campanias_activas or mapa_asignaciones.get(clave):
                fila[1].pop('segmento_pendiente', None)
            for indice, campo in ((2, 'segmento'), (3, 'jefatura'), (4, 'tipo_negocio'), (5, 'proforma'), (6, 'backup')):
                fila[indice] = celda_seguimiento_automatica(clasificacion[campo])
            asignacion = mapa_asignaciones.get(clave)
            fila[3]['de_maestros'] = bool(asignacion and normalizar_jefe_site(asignacion.jefe_site))
    actualizar_metadata_hoja_seguimiento(hoja_aux)
    if solo_aux:
        return contenido

    hoja_precios = hojas['precios']
    estilos_automaticos_seguimiento(hoja_precios)
    precios_por_periodo_tipo = defaultdict(list)
    for item in proformas:
        clave = (item.periodo, tipo_hora_seguimiento(item.tipo_hora))
        if not any(abs(float(item.precio or 0) - existente) < 0.005 for existente in precios_por_periodo_tipo[clave]):
            precios_por_periodo_tipo[clave].append(float(item.precio or 0))
    filas_tipo = {}
    for indice, fila in enumerate(hoja_precios.get('filas', [])):
        tipo = valor_fila_seguimiento(fila, 1)
        if tipo:
            filas_tipo[normalizar_header(tipo)] = indice
    claves_precios_activas = {
        (item.periodo, normalizar_header(tipo_hora_seguimiento(item.tipo_hora)))
        for item in proformas
    }
    for periodo in periodos:
        columna = int(periodo[4:]) + 1
        for fila in hoja_precios.get('filas', [])[:13]:
            if normalizar_header(valor_fila_seguimiento(fila, 1)) in {
                'diurnas', 'nocturnas', 'feriados', 'diurnas ii', 'nocturnas ii',
                'feriados ii', 'capacitaciones', 'capacitaciones ii',
            } and columna < len(fila):
                fila[columna] = celda_seguimiento_automatica()
    hoja_precios['filas'] = hoja_precios.get('filas', [])[:13] + [
        fila for fila in hoja_precios.get('filas', [])[13:]
        if (
            periodo_valor_seguimiento(valor_fila_seguimiento(fila, 1)) not in periodos
            or (
                periodo_valor_seguimiento(valor_fila_seguimiento(fila, 1)),
                normalizar_header(tipo_hora_seguimiento(valor_fila_seguimiento(fila, 3))),
            ) in claves_precios_activas
        )
    ]
    for (periodo, tipo), valores in precios_por_periodo_tipo.items():
        indice_columna = int(periodo[4:]) + 1
        tipos_destino = [tipo]
        if len(valores) > 1 and not tipo.endswith(' II'):
            tipos_destino.append(f'{tipo} II')
        for posicion, precio in enumerate(sorted(valores)):
            destino = tipos_destino[min(posicion, len(tipos_destino) - 1)]
            indice_fila = filas_tipo.get(normalizar_header(destino))
            if indice_fila is not None and indice_columna < len(hoja_precios['filas'][indice_fila]):
                hoja_precios['filas'][indice_fila][indice_columna] = celda_seguimiento_automatica(precio, estilo='auto_money')
        for fila in hoja_precios.get('filas', [])[13:]:
            if periodo_valor_seguimiento(valor_fila_seguimiento(fila, 1)) != periodo:
                continue
            tipo_fila = valor_fila_seguimiento(fila, 3)
            candidatos = precios_por_periodo_tipo.get((periodo, tipo_fila), [])
            if candidatos:
                fila[2] = celda_seguimiento_automatica(candidatos[0], estilo='auto_money')
            else:
                fila[2] = celda_seguimiento_automatica()
    actualizar_metadata_hoja_seguimiento(hoja_precios)

    hoja_2026 = hojas[year_base]
    estilos_automaticos_seguimiento(hoja_2026)
    cabecera_2026 = hoja_2026.get('filas', [])[:1]
    filas_2026 = hoja_2026.get('filas', [])[1:]
    for fila in filas_2026:
        nombre_origen = valor_fila_seguimiento(fila, 5)
        clasificacion = mapa_aux.get(normalizar_header(nombre_origen))
        if not clasificacion:
            continue
        for indice, campo in ((0, 'tipo_negocio'), (1, 'proforma'), (16, 'segmento'), (18, 'jefatura')):
            fila[indice] = celda_seguimiento_automatica(clasificacion[campo])
    estados_por_periodo = defaultdict(set)
    for fila in filas_2026:
        periodo_fila = periodo_valor_seguimiento(valor_fila_seguimiento(fila, 2))
        if periodo_fila:
            estados_por_periodo[periodo_fila].add(normalizar_header(valor_fila_seguimiento(fila, 3)))

    historicas_2026 = []
    for fila in filas_2026:
        periodo_fila = periodo_valor_seguimiento(valor_fila_seguimiento(fila, 2))
        if not periodo_fila:
            historicas_2026.append(fila)
            continue
        estado_correcto = 'Definitiva' if es_cierre_auxiliar(
            periodo_fila, valor_fila_seguimiento(fila, 0), valor_fila_seguimiento(fila, 5)
        ) else 'Proyectada'
        estado_actual = normalizar_header(valor_fila_seguimiento(fila, 3))
        clave_correcta = normalizar_header(estado_correcto)
        if clave_correcta in estados_por_periodo[periodo_fila] and estado_actual != clave_correcta:
            continue
        if estado_actual != clave_correcta:
            fila[3] = celda_seguimiento_automatica(estado_correcto, estilo='auto_text')
        if periodo_fila in periodos:
            continue
        historicas_2026.append(fila)
    nuevas_2026 = []
    for item in proformas:
        clasificacion = mapa_aux[normalizar_header(item.segmento)]
        numero = len(cabecera_2026) + len(historicas_2026) + len(nuevas_2026) + 1
        horas = float(item.total_horas or 0)
        precio = float(item.precio or 0)
        monto_horas = float(item.monto_fijo or 0)
        bono = float(item.monto_variable or 0)
        porcentaje = float(item.bono_porcentaje_total or 0) / 100
        total = float(item.total_proyeccion or 0)
        tipo_hora = tipo_hora_seguimiento(item.tipo_hora)
        estado_periodo = 'Definitiva' if es_cierre_auxiliar(item.periodo, item.negocio, item.segmento) else 'Proyectada'
        valores = [
            clasificacion['tipo_negocio'], clasificacion['proforma'], fecha_periodo(item.periodo), estado_periodo,
            fecha_periodo(item.periodo), item.segmento, horas, precio, monto_horas, porcentaje, bono,
            monto_horas + bono, 0, total, None, meses_nombre[int(item.periodo[4:]) - 1],
            clasificacion['segmento'], tipo_hora, clasificacion['jefatura'], None,
        ]
        estilos = ['auto_text', 'auto_text', 'auto_date', 'auto_text', 'auto_date', 'auto_text', 'auto_number', 'auto_money', 'auto_money', 'auto_percent', 'auto_money', 'auto_money', 'auto_money', 'auto_money', 'auto_text', 'auto_text', 'auto_text', 'auto_text', 'auto_text', 'auto_text']
        fila_anterior = max(1, numero - 1)
        formulas = {
            0: f'=VLOOKUP($Q{numero},aux!$C$2:$E$1660,3,0)',
            1: f'=VLOOKUP($Q{numero},aux!$C$2:$EF$1660,4,0)',
            8: f'=G{numero}*H{numero}',
            10: f'=I{numero}*J{numero}',
            11: f'=I{numero}+K{numero}',
            13: f'=SUM(L{numero}:M{numero})',
            15: f'=TEXT(E{numero},"MMMM")',
            16: f'=IF(F{numero}="Penalización por adhesión",Q{fila_anterior},VLOOKUP($F{numero},aux!$B$2:$C$1066,2,0))',
            17: f'=IFERROR(IF(G{numero}<0,"x",VLOOKUP($H{numero},Precios!$C$13:$D$740,2,0)),"-")',
            18: f'=IFERROR(VLOOKUP(Q{numero},aux!$C$2:$D$1430,2,0),"-")',
        }
        fila = [celda_seguimiento_automatica(valor, formulas.get(indice), estilos[indice]) for indice, valor in enumerate(valores)]
        while len(fila) < hoja_2026['cantidad_columnas']:
            fila.append(celda_seguimiento_automatica())
        fila[5]['proforma_id'] = item.id
        nuevas_2026.append(fila)
    hoja_2026['filas'] = cabecera_2026 + historicas_2026 + nuevas_2026
    # El libro base trae referencias antiguas eliminadas en algunas fórmulas
    # de Segmento y en dos controles laterales. Se reparan en la vista viva:
    # las penalizaciones heredan el segmento anterior y los controles sin
    # fuente se neutralizan en cero para que ninguna cadena conserve #REF!.
    for numero_fila, fila in enumerate(hoja_2026['filas'][1:], start=2):
        if len(fila) > 16 and '#REF!' in str(fila[16].get('f') or ''):
            fila[16]['f'] = fila[16]['f'].replace('#REF!', f'Q{max(1, numero_fila - 1)}')
    if cabecera_2026 and len(cabecera_2026[0]) > 32:
        resumen = cabecera_2026[0]
        valor_x = float(valor_fila_seguimiento(resumen, 23) or 0)
        valor_y = float(valor_fila_seguimiento(resumen, 24) or 0)
        resumen[27] = celda_seguimiento_automatica(0, '=0', 'auto_number')
        resumen[28] = celda_seguimiento_automatica(0, '=0', 'auto_number')
        resumen[29] = celda_seguimiento_automatica(0, '=IFERROR(AC1/AB1,0)', 'auto_percent')
        resumen[30] = celda_seguimiento_automatica(valor_x, '=X1+AB1', 'auto_money')
        resumen[31] = celda_seguimiento_automatica(valor_y, '=Y1+AC1', 'auto_money')
        resumen[32] = celda_seguimiento_automatica(valor_y / valor_x if valor_x else 0, '=IFERROR(AF1/AE1,0)', 'auto_percent')
    hoja_2026['referencias_rotas'] = [
        f'{chr(64 + indice_columna)}{indice_fila}'
        for indice_fila, fila in enumerate(hoja_2026['filas'], start=1)
        for indice_columna, celda in enumerate(fila, start=1)
        if indice_columna <= 26 and '#REF!' in str(celda.get('f') or '')
    ]
    actualizar_metadata_hoja_seguimiento(hoja_2026)

    hoja_auxiliar = hojas['auxiliar_horas_plp_masivo']
    estilos_automaticos_seguimiento(hoja_auxiliar)
    cabecera_auxiliar = hoja_auxiliar.get('filas', [])[:1]
    for fila in hoja_auxiliar.get('filas', [])[1:]:
        periodo_fila = periodo_valor_seguimiento(valor_fila_seguimiento(fila, 3))
        if not periodo_fila:
            continue
        clave_fila = clave_horas_auxiliar_personal(
            periodo_fila, valor_fila_seguimiento(fila, 0),
            valor_fila_seguimiento(fila, 1), valor_fila_seguimiento(fila, 2),
        )
        ajuste = ajustes_auxiliar.get(clave_fila)
        if ajuste is not None:
            if 'planificadas_plp' in ajuste:
                fila[5] = celda_seguimiento_automatica(ajuste['planificadas_plp'], estilo='auto_number')
            if 'definitiva' in ajuste:
                fila[7] = celda_seguimiento_automatica(ajuste.get('definitiva'), estilo='auto_number')
            if 'brutas' in ajuste:
                fila[9] = celda_seguimiento_automatica(ajuste.get('brutas'), estilo='auto_number')
            if 'adh' in ajuste:
                fila[11] = celda_seguimiento_automatica(ajuste.get('adh'), estilo='auto_percent')
        elif int(periodo_fila[4:]) >= 7:
            fila[7] = celda_seguimiento_automatica(None, estilo='auto_number')
    # Cada período presente en las Proformas se reconstruye completo. Esto
    # evita conservar una versión anterior junto con la nueva cuando el cierre
    # definitivo de M-2 reemplaza a la proyección.
    historicas_auxiliar = [
        fila for fila in hoja_auxiliar.get('filas', [])[1:]
        if periodo_valor_seguimiento(valor_fila_seguimiento(fila, 3)) not in periodos
    ]
    total_por_campania = defaultdict(float)
    totales_cierre_brutas = defaultdict(lambda: {'definitiva': 0.0, 'brutas': 0.0})
    for item in proformas:
        total_por_campania[(item.periodo, normalizar_header(item.segmento))] += float(item.total_horas or 0)
        tipo_hora = tipo_hora_seguimiento(item.tipo_hora)
        ajuste = ajustes_auxiliar.get(clave_horas_auxiliar_personal(item.periodo, item.negocio, item.segmento, tipo_hora)) or {}
        clave_campania = (item.periodo, normalizar_header(item.segmento))
        totales_cierre_brutas[clave_campania]['definitiva'] += float(ajuste.get('definitiva') or 0)
        totales_cierre_brutas[clave_campania]['brutas'] += float(ajuste.get('brutas') or 0)
    nuevas_auxiliar = []
    for item in proformas:
        numero = len(cabecera_auxiliar) + len(historicas_auxiliar) + len(nuevas_auxiliar) + 1
        horas = float(item.total_horas or 0)
        precio = float(item.precio or 0)
        total_campania = total_por_campania[(item.periodo, normalizar_header(item.segmento))]
        participacion = horas / total_campania if total_campania else 0
        tipo_hora = tipo_hora_seguimiento(item.tipo_hora)
        clave_fila = clave_horas_auxiliar_personal(item.periodo, item.negocio, item.segmento, tipo_hora)
        ajuste = ajustes_auxiliar.get(clave_fila) or {}
        # F es una carga de planificación independiente. N conserva la Proforma.
        # La clave nueva evita reutilizar valores antiguos copiados de Proforma.
        horas_proyectadas = ajuste.get('planificadas_plp')
        es_definitiva = es_cierre_auxiliar(item.periodo, item.negocio, item.segmento)
        cierre_cargado = es_definitiva and all(
            ajuste.get(campo) is not None for campo in ('definitiva', 'brutas', 'adh')
        )
        horas_definitivas = ajuste.get('definitiva') if cierre_cargado else None
        horas_brutas = ajuste.get('brutas') if cierre_cargado else None
        adhesion = ajuste.get('adh') if cierre_cargado else None
        totales_campania = totales_cierre_brutas[(item.periodo, normalizar_header(item.segmento))]
        if horas_brutas is None:
            horas_con_tope = None
        elif ajuste.get('brutas_con_tope') is not None:
            horas_con_tope = ajuste['brutas_con_tope']
        elif totales_campania['definitiva'] and totales_campania['brutas'] > totales_campania['definitiva'] * 1.03:
            horas_con_tope = totales_campania['definitiva'] * 1.03 * float(horas_brutas) / totales_campania['brutas']
        else:
            horas_con_tope = float(horas_brutas)
        horas_netas = horas_con_tope * (1 + float(adhesion or 0)) if horas_con_tope is not None else None
        horas_facturadas_proyectadas = 0 if es_definitiva else horas
        horas_facturadas_definitivas = horas if cierre_cargado else 0
        valores = [
            item.negocio, item.segmento, tipo_hora, fecha_periodo(item.periodo), item.estado_proforma or 'Proyectada', horas_proyectadas,
            ('Cargado' if cierre_cargado else 'Pendiente' if es_definitiva else 'No aplica'),
            horas_definitivas, horas_netas, horas_brutas, horas_con_tope, adhesion, None,
            horas_facturadas_proyectadas, participacion, horas_facturadas_definitivas,
            precio,
            precio * float(horas_con_tope or 0),
            -precio * (float(horas_con_tope or 0) - float(horas_netas or 0)),
        ]
        estilos = ['auto_text', 'auto_text', 'auto_text', 'auto_date', 'auto_text', 'auto_number', 'auto_text', 'auto_number', 'auto_number', 'auto_number', 'auto_number', 'auto_percent', 'auto_text', 'auto_number', 'auto_percent', 'auto_number', 'auto_money', 'auto_money', 'auto_money']
        formulas = {
            8: f'=K{numero}*L{numero}+K{numero}',
            10: (
                f'=IFERROR(IF(SUMIFS(J:J,D:D,D{numero},B:B,B{numero})/'
                f'SUMIFS(H:H,D:D,D{numero},B:B,B{numero})>103%,'
                f'(SUMIFS(H:H,D:D,D{numero},B:B,B{numero})*1.03*J{numero}/'
                f'SUMIFS(J:J,D:D,D{numero},B:B,B{numero})),J{numero}),"-")'
            ),
            14: f'=N{numero}/SUMIFS(N:N,B:B,B{numero},D:D,D{numero})',
            17: f'=Q{numero}*K{numero}',
            18: f'=-Q{numero}*(K{numero}-I{numero})',
        }
        fila = [celda_seguimiento_automatica(valor, formulas.get(indice), estilos[indice]) for indice, valor in enumerate(valores)]
        while len(fila) < hoja_auxiliar['cantidad_columnas']:
            fila.append(celda_seguimiento_automatica())
        nuevas_auxiliar.append(fila)
    hoja_auxiliar['filas'] = cabecera_auxiliar + historicas_auxiliar + nuevas_auxiliar
    actualizar_metadata_hoja_seguimiento(hoja_auxiliar)
    contenido['periodos_definitivos_auxiliar'] = sorted(periodos_definitivos_auxiliar)
    contenido['cierres_auxiliar'] = sorted(cierres_auxiliar)

    hoja_base = hojas['base_objetivo_masivo']
    estilos_automaticos_seguimiento(hoja_base)
    reglas_objetivo = reglas_plantilla(hoja_base.get('filas', [])[2:], normalizar_header)
    prefijo_base = hoja_base.get('filas', [])[:2]
    historicas_base = [
        fila for fila in hoja_base.get('filas', [])[2:]
        if periodo_valor_seguimiento(valor_fila_seguimiento(fila, 5)) not in periodos
    ]
    nuevas_base = []
    for item in proformas:
        clasificacion = mapa_aux[normalizar_header(item.segmento)]
        numero = len(prefijo_base) + len(historicas_base) + len(nuevas_base) + 1
        horas_facturadas = float(item.total_horas or 0)
        precio = float(item.precio or 0)
        bono = float(item.monto_variable or 0)
        tipo_hora = tipo_hora_seguimiento(item.tipo_hora)
        es_definitiva = es_cierre_auxiliar(item.periodo, item.negocio, item.segmento)
        # Se calcula con Auxiliar cuando todas las jornadas estén disponibles.
        horas_objetivo = 0.0

        monto_horas = horas_facturadas * precio
        total = monto_horas + bono
        vh_alcanzado = total / horas_facturadas if horas_facturadas else 0
        # El bono informado por la Proforma es un adicional alcanzable. No
        # forma parte del teórico: el objetivo monetario es horas por tarifa.
        valor_hora_objetivo = precio
        facturacion_objetivo_horas = horas_objetivo * precio
        objetivo_bono = 0.0
        estado_periodo = 'Definitiva' if es_definitiva else 'Proyectada'
        valores = [clasificacion['tipo_negocio'], 'Personal Masivo', clasificacion['proforma'], clasificacion['segmento'], tipo_hora, fecha_periodo(item.periodo), horas_objetivo, horas_facturadas, precio, monto_horas, None, bono, 0, 0, total, estado_periodo, valor_hora_objetivo, vh_alcanzado, facturacion_objetivo_horas, objetivo_bono, facturacion_objetivo_horas + objetivo_bono, monto_horas, bono, 0, total]
        estilos = ['auto_text', 'auto_text', 'auto_text', 'auto_text', 'auto_text', 'auto_date', 'auto_number', 'auto_number', 'auto_money', 'auto_money', 'auto_money', 'auto_money', 'auto_money', 'auto_money', 'auto_money', 'auto_text', 'auto_money', 'auto_money', 'auto_money', 'auto_money', 'auto_money', 'auto_money', 'auto_money', 'auto_money', 'auto_money']
        formulas = {9: f'=H{numero}*I{numero}', 14: f'=SUM(J{numero}:N{numero})', 17: f'=IFERROR(O{numero}/H{numero},0)', 18: f'=G{numero}*I{numero}', 19: '=0', 20: f'=S{numero}', 21: f'=J{numero}', 22: f'=L{numero}', 23: f'=M{numero}', 24: f'=V{numero}+W{numero}+X{numero}'}
        valores[6] = None  # Objetivo calculado abajo, distinto de un cero manual del Excel.
        fila_base = [celda_seguimiento_automatica(valor, formulas.get(indice), estilos[indice]) for indice, valor in enumerate(valores)]
        # Conserva el origen para publicar únicamente el lote que cambió.
        fila_base[3]['tipo_proforma'] = item.tipo_proforma
        fila_base[3]['proforma_id'] = item.id
        if (ajustes_normalizacion.get(normalizar_header(item.segmento)) or {}).get('jefatura_manual'):
            fila_base[3]['jefatura_manual'] = clasificacion['jefatura']
        nuevas_base.append(fila_base)
    hoja_base['filas'] = prefijo_base + historicas_base + nuevas_base
    recalcular_objetivos(
        hoja_base['filas'], hoja_auxiliar['filas'], reglas_objetivo,
        normalizar_header, periodo_valor_seguimiento,
        mapa_campanias={clave: datos['segmento'] for clave, datos in mapa_aux.items()},
        periodos=periodos | {ajuste.get('periodo') for ajuste in ajustes_auxiliar.values()},
    )
    actualizar_metadata_hoja_seguimiento(hoja_base)
    contenido['automatico_desde_proforma'] = True
    contenido['periodos_proforma'] = sorted({item.periodo for item in proformas})
    return contenido


def filas_dashboard_desde_seguimiento_personal(contenido, periodo, tipo_proforma=None, controles=None):
    """Convierte Base objetivo Masivo en filas válidas del dashboard."""
    periodo_compacto = periodo_valor_seguimiento(periodo)
    if not periodo_compacto:
        return [], ['El período no es válido']
    mes = f'{periodo_compacto[:4]}-{periodo_compacto[4:]}'
    hojas = contenido.get('hojas') or {}
    hoja_base = hojas.get('base_objetivo_masivo') or {}
    hoja_aux = hojas.get('aux') or {}

    aux_por_segmento = {}
    for fila in hoja_aux.get('filas', [])[1:]:
        segmento = str(valor_fila_seguimiento(fila, 2) or '').strip()
        if segmento:
            aux_por_segmento.setdefault(normalizar_header(segmento), {
                'jefatura': normalizar_jefe_site(valor_fila_seguimiento(fila, 3)) or '',
                'tipo_negocio': str(valor_fila_seguimiento(fila, 4) or '').strip(),
                'cliente': str(valor_fila_seguimiento(fila, 5) or '').strip(),
            })

    asignaciones = AsignacionComercial.query.filter_by(activa=True).all()
    asignaciones_personal = [
        item for item in asignaciones
        if normalizar_header(item.cliente).startswith('personal')
    ]

    gerentes_por_grupo_y_jefe = defaultdict(set)
    for item in asignaciones_personal:
        grupo = normalizar_tipo_negocio_personal(item.cliente, item.tipo_negocio, item.campania)
        jefe = normalizar_jefe_site(item.jefe_site)
        gerente = normalizar_gerente(item.gerente)
        if jefe and gerente:
            gerentes_por_grupo_y_jefe[(grupo, jefe)].add(gerente)

    def asignacion_para(cliente, campania):
        clave_cliente = normalizar_header(cliente)
        clave_campania = normalizar_header(campania)
        candidatas = [
            item for item in asignaciones_personal
            if clave_campania in {
                normalizar_header(item.campania), normalizar_header(item.subcampania),
            }
        ]
        exactas = [item for item in candidatas if normalizar_header(item.cliente) == clave_cliente]
        return (exactas or candidatas or [None])[0]

    pasos = {nombre: {'aplica': True, 'errores': []} for nombre in (
        'Proforma', 'Auxiliar Horas PLP', 'Cierre de tráfico', 'Aux y Datos Maestros',
        'Precios', 'Hoja anual', 'Base objetivo y dashboard',
    )}
    errores = pasos['Aux y Datos Maestros']['errores']
    ajustes_auxiliar = contenido.get('ajustes_auxiliar_horas') or {}
    consulta_proformas = ProformaPersonal.query.filter_by(periodo=periodo_compacto)
    if tipo_proforma:
        consulta_proformas = consulta_proformas.filter_by(tipo_proforma=tipo_proforma)
    proformas_periodo = consulta_proformas.all()
    por_id = {item.id: item for item in proformas_periodo}
    if not por_id:
        pasos['Proforma']['errores'].append('Importá una proforma para el período.')
    pasos['Auxiliar Horas PLP']['aplica'] = False
    pasos['Cierre de tráfico']['aplica'] = any(item.estado_proforma == 'Definitiva' for item in proformas_periodo)
    aux_por_origen = {normalizar_header(valor_fila_seguimiento(f, 1)): f for f in hoja_aux.get('filas', [])[1:]}
    anuales = {f[5].get('proforma_id'): f for f in hojas.get(str(current_app.config['PLP_BASE_YEAR']), {}).get('filas', [])[1:] if len(f) > 5}
    for item in proformas_periodo:
        aux = aux_por_origen.get(normalizar_header(item.segmento), [])
        campos = ('segmento', 'jefatura', 'tipo de negocio', 'proforma')
        faltan = [campo for i, campo in enumerate(campos, 2) if not valor_fila_seguimiento(aux, i)]
        if len(aux) > 1 and aux[1].get('segmento_pendiente'):
            faltan.append('confirmación del segmento')
        if faltan:
            errores.append(f'{item.segmento}: completá {", ".join(faltan)} en Aux.')
        anual = anuales.get(item.id, [])
        if valor_fila_seguimiento(anual, 7) != float(item.precio or 0):
            pasos['Precios']['errores'].append(f'{item.segmento}: revisá el precio de {item.tipo_hora}.')
        if not anual or any(valor_fila_seguimiento(anual, i) != float(valor or 0) for i, valor in (
            (6, item.total_horas), (8, item.monto_fijo), (10, item.monto_variable), (13, item.total_proyeccion),
        )):
            pasos['Hoja anual']['errores'].append(f'{item.segmento}: la hoja anual no coincide con la proforma ({item.tipo_hora}).')
    filas_con_bono_adicional = {
        (normalizar_header(item.segmento), normalizar_header(tipo_hora_seguimiento(item.tipo_hora)))
        for item in proformas_periodo
    }
    por_campania = defaultdict(list)
    for item in proformas_periodo:
        por_campania[(item.negocio, item.segmento)].append(item)
    for (grupo, campania), items in por_campania.items():
        ajustes_items = [
            ajustes_auxiliar.get(clave_horas_auxiliar_personal(
                item.periodo, item.negocio, item.segmento, tipo_hora_seguimiento(item.tipo_hora),
            )) or {}
            for item in items
        ]
        es_definitiva = any(
            (item.estado_proforma or 'Proyectada') == 'Definitiva' for item in items
        )
        if es_definitiva:
            incompletas = [
                tipo_hora_seguimiento(item.tipo_hora)
                for item, ajuste in zip(items, ajustes_items)
                if ajuste.get('definitiva') is None
                or ajuste.get('brutas') is None
                or ajuste.get('adh') is None
            ]
            if incompletas:
                pasos['Cierre de tráfico']['errores'].append(
                    f'{campania}: complete H, Brutas y % ADH para {", ".join(incompletas)} antes de publicar la definitiva'
                )

    filas_dashboard = []
    for fila in hoja_base.get('filas', [])[2:]:
        if periodo_valor_seguimiento(valor_fila_seguimiento(fila, 5)) != periodo_compacto:
            continue
        if tipo_proforma and (len(fila) <= 3 or not isinstance(fila[3], dict) or fila[3].get('tipo_proforma') != tipo_proforma):
            continue
        tipo_negocio = str(valor_fila_seguimiento(fila, 0) or '').strip()
        cliente = str(valor_fila_seguimiento(fila, 2) or '').strip()
        campania = str(valor_fila_seguimiento(fila, 3) or '').strip()
        tipo_jornada = str(valor_fila_seguimiento(fila, 4) or '').strip()
        item = por_id.get(fila[3].get('proforma_id'))
        objetivo_calculado = valor_fila_seguimiento(fila, 6)
        if objetivo_calculado is None or not math.isfinite(float(objetivo_calculado)) or objetivo_calculado < 0:
            origen = item.segmento if item else campania
            valor = 'sin calcular' if objetivo_calculado is None else f'{objetivo_calculado:.4f}'.rstrip('0').rstrip('.').replace('.', ',')
            pasos['Base objetivo y dashboard']['errores'].append(
                f'{origen} · {tipo_jornada}: revisá el objetivo de horas ({valor}). '
                'Para publicar debe estar calculado y ser mayor o igual a cero.'
            )
        if item and fila[6].get('requiere_plp'):
            pasos['Auxiliar Horas PLP']['aplica'] = True
            clave = clave_horas_auxiliar_personal(item.periodo, item.negocio, item.segmento, tipo_jornada)
            if (ajustes_auxiliar.get(clave) or {}).get('planificadas_plp') is None:
                pasos['Auxiliar Horas PLP']['errores'].append(f'{item.segmento} · {tipo_jornada}: cargá y guardá las horas planificadas PLP.')
        normalizacion = aux_por_segmento.get(normalizar_header(campania), {})
        tipo_negocio = tipo_negocio or normalizacion.get('tipo_negocio') or ''
        cliente = cliente or normalizacion.get('cliente') or 'Personal'
        tipo_negocio = normalizar_tipo_negocio_personal(cliente, tipo_negocio, campania)
        if item and tipo_negocio not in grupos_dashboard_tipo_proforma(item.tipo_proforma):
            errores.append(f'{campania}: el grupo {tipo_negocio} no corresponde a la proforma {item.tipo_proforma}.')
        cliente = 'Personal'
        asignacion = asignacion_para(cliente, campania)
        jefatura = (
            normalizar_jefe_site(asignacion.jefe_site if asignacion else '')
            or normalizacion.get('jefatura')
            or ''
        )
        if isinstance(fila[3], dict) and 'jefatura_manual' in fila[3]:
            jefatura = fila[3]['jefatura_manual']
        gerente = (asignacion.gerente or '').strip() if asignacion else ''
        if not asignacion and jefatura:
            gerentes = gerentes_por_grupo_y_jefe.get((tipo_negocio, jefatura), set())
            if len(gerentes) == 1:
                gerente = next(iter(gerentes))
        faltantes = []
        if not cliente:
            faltantes.append('empresa/proforma')
        if not tipo_negocio:
            faltantes.append('tipo de negocio')
        if not jefatura:
            faltantes.append('jefatura')
        if not gerente:
            faltantes.append('gerente')
        if faltantes:
            errores.append(f'{campania or "Campaña sin nombre"}: falta {", ".join(faltantes)} en Aux/Datos Maestros')
            continue

        numero = lambda indice: float(valor_fila_seguimiento(fila, indice) or 0)
        ajuste_neto = numero(12)
        bono_adicional = (
            normalizar_header(campania), normalizar_header(tipo_jornada)
        ) in filas_con_bono_adicional
        filas_dashboard.append({
            '_importacion_directa_personal': True,
            'fecha': f'{mes}-01',
            'mes': mes,
            'cliente': cliente,
            'gerente': gerente,
            'jefe_site': jefatura,
            'campania': campania,
            'subcampania': campania,
            'tipo_negocio': tipo_negocio,
            'es_next_gen': False,
            'objetivo_separar_ajuste_vh': False,
            'tipo_jornada': tipo_jornada,
            'horas_objetivo': numero(6),
            'horas_facturadas': numero(7),
            'horas_penalizadas': 0,
            'valor_hora_objetivo': numero(8) if bono_adicional else (numero(16) or numero(8)),
            'valor_hora': numero(8),
            'facturado_horas_manual': numero(9),
            'total_facturado_manual': numero(14),
            'control_facturado_horas': numero(21),
            'control_variable_productivo': numero(22),
            'control_penalizaciones_bonos': ajuste_neto,
            'control_total_facturado': numero(14),
            'control_objetivo_total': numero(18) if bono_adicional else numero(20),
            'tarifacion': numero(10),
            'importe_fijo': None,
            'variable_objetivo': 0 if bono_adicional else numero(19),
            'variable_productivo': numero(11),
            'bonos': max(ajuste_neto, 0),
            'penalizaciones': min(ajuste_neto, 0),
            'netx_gen': 0,
            'otros': numero(13),
            'estado_personal': str(valor_fila_seguimiento(fila, 15) or 'Proyectada'),
        })
    tipos_definitivos = {item.tipo_proforma for item in proformas_periodo if item.estado_proforma == 'Definitiva'}
    if tipos_definitivos:
        movimientos = HistorialCambio.query.filter_by(entidad='proforma_personal', accion='importacion').order_by(HistorialCambio.id.desc())
        for movimiento in movimientos:
            datos = movimiento._json(movimiento.despues) or {}
            tipos_lote = {f.get('tipo_proforma') for f in datos.get('proformas') or [] if f.get('periodo') == periodo_compacto}
            for tipo in tipos_definitivos.intersection(tipos_lote):
                anteriores = set((datos.get('grupos_dashboard_previos') or {}).get(periodo_compacto) or [])
                faltan = anteriores - {f['tipo_negocio'] for f in filas_dashboard}
                if faltan:
                    pasos['Base objetivo y dashboard']['errores'].append('La definitiva no contiene grupos del lote anterior: ' + ', '.join(sorted(faltan)) + '. Revise el archivo antes de actualizar el dashboard.')
            tipos_definitivos.difference_update(tipos_lote)
            if not tipos_definitivos:
                break
    if not filas_dashboard or len(filas_dashboard) != len(proformas_periodo):
        pasos['Base objetivo y dashboard']['errores'].append(f'{mes}: hay {len(filas_dashboard)} filas publicables de {len(proformas_periodo)}.')
    for paso in pasos.values():
        paso['errores'] = sorted(set(paso['errores']))
    if controles is not None:
        controles.update(pasos)
    return filas_dashboard, sorted({mensaje for paso in pasos.values() for mensaje in paso['errores']})


@main_bp.route('/api/seguimiento-personal/dashboard', methods=['POST'])
@carga_requerida
def api_publicar_seguimiento_personal_dashboard():
    data = request.get_json(silent=True) or {}
    importacion_id = data.get('importacion_id')
    importacion = db.session.get(SeguimientoPersonalImportacion, importacion_id) if str(importacion_id or '').isdigit() else None
    if not importacion:
        return jsonify({'success': False, 'errores': ['La configuración de seguimiento ya no existe']}), 404
    periodo_compacto = periodo_valor_seguimiento(data.get('periodo'))
    if not periodo_compacto:
        return jsonify({'success': False, 'errores': ['Seleccione un período antes de pasar los datos al dashboard']}), 400
    mes = f'{periodo_compacto[:4]}-{periodo_compacto[4:]}'
    if not ProformaPersonal.query.filter_by(periodo=periodo_compacto).first():
        return jsonify({'success': False, 'errores': [f'No hay una Proforma activa para {mes}']}), 400

    contenido = aplicar_proformas_a_seguimiento(contenido_seguimiento_personal(importacion))
    filas, errores = filas_dashboard_desde_seguimiento_personal(contenido, periodo_compacto)
    if errores:
        return jsonify({'success': False, 'errores': errores[:30]}), 400

    tipos = sorted({item.tipo_proforma for item in ProformaPersonal.query.filter_by(periodo=periodo_compacto).all()})
    try:
        resultado = reemplazar_dashboard_personal(mes, filas, importacion_id=importacion.id, tipos_proforma=tipos,
                                                  grupos_alcance={fila['tipo_negocio'] for fila in filas})
    except ValueError as error:
        db.session.rollback()
        return jsonify({'success': False, 'errores': [str(error)]}), 400
    db.session.commit()
    return jsonify(resultado)


def reemplazar_dashboard_personal(mes, filas, sincronizacion=False, importacion_id=None, tipo_proforma=None, origen_historial_id=None, tipos_proforma=None, grupos_alcance=None):
    """Publica el mes calculado dentro de la transacción del llamador."""
    existentes = query_reemplazo_personal_mes({'mes': mes}).all()
    tipos_alcance = tipos_proforma or ([tipo_proforma] if tipo_proforma else [])
    if tipos_alcance:
        grupos_permitidos = set().union(*(grupos_dashboard_tipo_proforma(tipo) for tipo in tipos_alcance))
        grupos = set(grupos_alcance) if grupos_alcance is not None else grupos_permitidos
        if not grupos.issubset(grupos_permitidos) or any(fila['tipo_negocio'] not in grupos for fila in filas):
            raise ValueError('La clasificación de las filas no coincide con los tipos de Proforma seleccionados.')
        existentes = [item for item in existentes if normalizar_tipo_negocio_personal(item.cliente, item.tipo_negocio, item.campania) in grupos]
    antes = [snapshot_modelo(registro) for registro in existentes]
    for registro in existentes:
        db.session.delete(registro)
    db.session.flush()

    nuevos = []
    for fila in filas:
        fila_sin_estado = {clave: valor for clave, valor in fila.items() if clave != 'estado_personal'}
        nuevos.append(crear_registro_facturacion(
            fila_sin_estado,
            exigir_configuracion_valor_hora=False,
            preservar_facturado_manual=True,
        ))
    db.session.flush()
    estados = sorted({fila['estado_personal'] for fila in filas})
    registrar_historial(
        'sincronizacion' if sincronizacion else ('edicion' if existentes else 'importacion'), 'seguimiento_personal_dashboard', mes,
        f'Personal {mes}: {len(filas)} fila(s) pasadas al dashboard ({" / ".join(estados)})',
        antes={'filas': antes},
        despues={'filas': [snapshot_modelo(registro) for registro in nuevos], 'importacion_id': importacion_id,
                 'tipo_proforma': tipo_proforma, 'tipos_proforma': tipos_alcance,
                 'grupos_dashboard': sorted(grupos) if tipos_alcance else [], 'origen_historial_id': origen_historial_id},
        detalle=(
            f'{"Los tipos " + ", ".join(tipos_alcance) if tipos_alcance else "El mes completo de Personal"} fueron reemplazados: {len(existentes)} fila(s) anteriores '
            f'por {len(nuevos)} fila(s) vigentes. La definitiva M-2 sustituye a la proyectada.'
        ),
    )
    return {
        'success': True,
        'mensaje': (
            f'{mes} actualizado en el dashboard: {len(nuevos)} fila(s) vigentes; '
            f'{len(existentes)} anterior(es) reemplazada(s).'
        ),
        'periodo': mes,
        'estados': estados,
        'creadas': len(nuevos),
        'reemplazadas': len(existentes),
    }


def grupos_dashboard_tipo_proforma(tipo_proforma):
    return {'Masivo': {'Personal CX', 'Personal SMB'}, 'Soporte': {'Personal Soporte'},
            'Personal Pay': {'Personal PPAY'}}[tipo_proforma]


def restaurar_dashboard_asociado_historial(origen_historial_id):
    """Restaura sólo las filas reemplazadas por ese movimiento, si siguen vigentes."""
    movimientos = [item for item in HistorialCambio.query.filter_by(
        entidad='seguimiento_personal_dashboard', accion='sincronizacion',
    ).order_by(HistorialCambio.id.desc()).all()
        if (item._json(item.despues) or {}).get('origen_historial_id') == origen_historial_id]
    for movimiento in movimientos:
        despues = movimiento._json(movimiento.despues) or {}
        tipo = despues.get('tipo_proforma')
        if not tipo:
            continue
        grupos = set(despues.get('grupos_dashboard') or grupos_dashboard_tipo_proforma(tipo))
        actuales = [fila for fila in query_reemplazo_personal_mes({'mes': movimiento.entidad_id}).all()
                    if normalizar_tipo_negocio_personal(fila.cliente, fila.tipo_negocio, fila.campania) in grupos]
        def ordenadas(filas):
            return sorted(filas, key=lambda fila: fila.get('id') or 0)
        if ordenadas([snapshot_modelo(fila) for fila in actuales]) != ordenadas(despues.get('filas') or []):
            raise ValueError('El dashboard de este grupo cambió después de esta carga. Deshaga primero los cambios posteriores para conservar los datos.')
        for fila in actuales:
            db.session.delete(fila)
        db.session.flush()
        for snapshot in (movimiento._json(movimiento.antes) or {}).get('filas') or []:
            columnas = {columna.name for columna in Facturacion2026.__table__.columns}
            datos = {clave: valor for clave, valor in snapshot.items() if clave in columnas}
            if datos.get('id') and db.session.get(Facturacion2026, datos['id']):
                datos.pop('id')
            datos['fecha'] = parse_fecha(datos['fecha'])
            registro = Facturacion2026(**datos)
            db.session.add(registro)
            guardar_justificaciones(registro, snapshot)
        db.session.flush()
    return bool(movimientos)


def sincronizar_proforma_definitiva_dashboard(importacion, periodo, tipo_proforma, origen_historial_id=None):
    """Publica un lote completo sólo cuando sus datos están listos para calcularlo."""
    if not importacion:
        return {'estado': 'pendiente', 'periodo': periodo, 'errores': ['Falta la configuración del seguimiento Personal.']}
    contenido = aplicar_proformas_a_seguimiento(contenido_seguimiento_personal(importacion))
    filas, errores = filas_dashboard_desde_seguimiento_personal(contenido, periodo, tipo_proforma)
    if errores:
        return {'estado': 'pendiente', 'periodo': periodo, 'errores': errores}
    mes = f'{periodo[:4]}-{periodo[4:]}'
    resultado = reemplazar_dashboard_personal(mes, filas, sincronizacion=True, importacion_id=importacion.id,
                                               tipo_proforma=tipo_proforma, origen_historial_id=origen_historial_id,
                                               grupos_alcance={fila['tipo_negocio'] for fila in filas})
    return {'estado': 'actualizado', 'periodo': periodo, 'creadas': resultado['creadas'], 'reemplazadas': resultado['reemplazadas']}


def sincronizar_definitivas_por_ajustes(importacion, entradas):
    alcances = set()
    for entrada in entradas:
        periodo = periodo_valor_seguimiento(entrada.get('periodo'))
        if not periodo:
            continue
        for item in ProformaPersonal.query.filter_by(periodo=periodo, estado_proforma='Definitiva').all():
            if (normalizar_header(item.negocio) == normalizar_header(entrada.get('grupo'))
                    and normalizar_header(item.segmento) == normalizar_header(entrada.get('campania'))
                    and normalizar_header(tipo_hora_seguimiento(item.tipo_hora)) == normalizar_header(entrada.get('tipo_vh'))):
                alcances.add((periodo, item.tipo_proforma))
    return [sincronizar_proforma_definitiva_dashboard(importacion, periodo, tipo)
            for periodo, tipo in sorted(alcances)]


def sincronizar_dashboard_al_deshacer_proforma(periodos, alcances=None):
    """Reconstruye sólo meses que ya se habían publicado desde Personal."""
    db.session.flush()
    ultima_importacion = SeguimientoPersonalImportacion.query.order_by(
        SeguimientoPersonalImportacion.creado_en.desc(), SeguimientoPersonalImportacion.id.desc(),
    ).first()
    for periodo in sorted(periodos):
        mes = f'{periodo[:4]}-{periodo[4:]}'
        publicacion = HistorialCambio.query.filter_by(
            entidad='seguimiento_personal_dashboard', entidad_id=mes,
        ).order_by(HistorialCambio.id.desc()).first()
        if not publicacion or publicacion.accion == 'deshacer':
            continue
        importacion_id = (publicacion._json(publicacion.despues) or {}).get('importacion_id')
        importacion = db.session.get(SeguimientoPersonalImportacion, importacion_id) if importacion_id else ultima_importacion
        if alcances:
            for tipo, periodo_alcance in sorted(alcances):
                if periodo_alcance != periodo:
                    continue
                filas_tipo = []
                if ProformaPersonal.query.filter_by(periodo=periodo, tipo_proforma=tipo).first():
                    if importacion is None:
                        raise ValueError('Restaure la configuración de seguimiento para recalcular el dashboard al deshacer.')
                    contenido = aplicar_proformas_a_seguimiento(contenido_seguimiento_personal(importacion))
                    filas_tipo, errores = filas_dashboard_desde_seguimiento_personal(contenido, periodo, tipo)
                    if errores:
                        raise ValueError('No se pudo recalcular el dashboard al deshacer: ' + ' | '.join(errores[:10]))
                reemplazar_dashboard_personal(mes, filas_tipo, sincronizacion=True,
                    importacion_id=importacion.id if importacion else None, tipo_proforma=tipo)
            continue
        filas = []
        if ProformaPersonal.query.filter_by(periodo=periodo).first():
            if importacion is None:
                raise ValueError('Restaure la configuración de seguimiento para recalcular el dashboard al deshacer.')
            contenido = aplicar_proformas_a_seguimiento(contenido_seguimiento_personal(importacion))
            filas, errores = filas_dashboard_desde_seguimiento_personal(contenido, periodo)
            if errores:
                raise ValueError('No se pudo recalcular el dashboard al deshacer: ' + ' | '.join(errores[:10]))
        reemplazar_dashboard_personal(mes, filas, sincronizacion=True, importacion_id=importacion.id if importacion else None)


@main_bp.route('/api/seguimiento-personal', methods=['GET'])
@login_requerido
def api_seguimiento_personal():
    importaciones = SeguimientoPersonalImportacion.query.order_by(
        SeguimientoPersonalImportacion.creado_en.desc(), SeguimientoPersonalImportacion.id.desc(),
    ).all()
    return jsonify({
        'success': True,
        'hojas': [{'clave': clave, 'nombre': nombre} for clave, nombre in hojas_seguimiento_personal().items()],
        'clave_hoja_facturacion': str(current_app.config['PLP_BASE_YEAR']),
        'importaciones': [item.to_dict() for item in importaciones],
    })


@main_bp.route('/api/seguimiento-personal/hoja', methods=['GET'])
@login_requerido
def api_hoja_seguimiento_personal():
    importacion_id = request.args.get('importacion_id', type=int)
    clave_hoja = request.args.get('hoja', '').strip()
    if clave_hoja not in hojas_seguimiento_personal():
        return jsonify({'success': False, 'errores': ['La hoja solicitada no es válida']}), 400
    importacion = db.session.get(SeguimientoPersonalImportacion, importacion_id) if importacion_id else SeguimientoPersonalImportacion.query.order_by(
        SeguimientoPersonalImportacion.creado_en.desc(), SeguimientoPersonalImportacion.id.desc(),
    ).first()
    if not importacion:
        return jsonify({'success': True, 'importacion': None, 'hoja': None})
    contenido = aplicar_proformas_a_seguimiento(contenido_seguimiento_personal(importacion))
    proformas = ProformaPersonal.query.order_by(ProformaPersonal.periodo.desc()).all()
    pendientes_normalizacion = set()
    nombres_proforma = {normalizar_header(item.segmento) for item in proformas}
    if clave_hoja in ('aux', 'auxiliar_horas_plp_masivo'):
        for fila in contenido['hojas']['aux']['filas'][1:]:
            nombre = valor_fila_seguimiento(fila, 1)
            if normalizar_header(nombre) in nombres_proforma and (fila[1].get('segmento_pendiente') or any(
                not str(valor_fila_seguimiento(fila, i) or '').strip() for i in range(2, 6)
            )):
                pendientes_normalizacion.add(nombre)
    periodos_disponibles = sorted({item.periodo for item in proformas}, reverse=True)
    validaciones_dashboard = {}
    controles_dashboard = {}
    impacto_dashboard = {}
    for periodo in periodos_disponibles:
        controles_dashboard[periodo] = {}
        filas_periodo, errores_periodo = filas_dashboard_desde_seguimiento_personal(contenido, periodo, controles=controles_dashboard[periodo])
        validaciones_dashboard[periodo] = errores_periodo
        mes = f'{periodo[:4]}-{periodo[4:]}'
        existentes = query_reemplazo_personal_mes({'mes': mes}).all()
        grupos_publicados = {item.get('tipo_negocio') for item in filas_periodo if item.get('tipo_negocio')}
        existentes_reemplazables = [item for item in existentes if normalizar_tipo_negocio_personal(item.cliente, item.tipo_negocio, item.campania) in grupos_publicados]
        grupos_actuales = {str(item.tipo_negocio or 'Sin clasificación') for item in existentes}
        grupos_nuevos = {str(item.get('tipo_negocio') or 'Sin clasificación') for item in filas_periodo}
        nuevas_claves = {normalizar_header(grupo) for grupo in grupos_publicados}
        impacto_dashboard[periodo] = {
            'filas_actuales': len(existentes_reemplazables), 'filas_nuevas': len(filas_periodo),
            'estados': sorted({item.get('estado_personal') for item in filas_periodo if item.get('estado_personal')}),
            'grupos_ausentes': sorted(grupo for grupo in grupos_actuales if normalizar_header(grupo) not in nuevas_claves),
        }
    if request.args.get('solo_controles') == '1':
        return jsonify(success=True, controles_dashboard=controles_dashboard, impacto_dashboard=impacto_dashboard)
    return jsonify({
        'success': True,
        'importacion': importacion.to_dict(),
        'hoja': contenido['hojas'][clave_hoja],
        'pendientes_normalizacion': sorted(pendientes_normalizacion),
        'jefes_site_disponibles': jefes_site_disponibles_personal() if clave_hoja == 'aux' else [],
        'periodos_proforma': periodos_disponibles,
        'tipos_proforma': sorted({item.tipo_proforma for item in proformas}),
        'periodos_definitivos_auxiliar': contenido.get('periodos_definitivos_auxiliar') or [],
        'cierres_auxiliar': contenido.get('cierres_auxiliar') or [],
        'validaciones_dashboard': validaciones_dashboard,
        'controles_dashboard': controles_dashboard,
        'impacto_dashboard': impacto_dashboard,
        'planificacion_plp_manual': True,
    })


def extraer_cierre_trafico_personal(contenido_archivo):
    """Lee hojas detalladas del cierre y devuelve horas por campaña/tipo."""
    from openpyxl import load_workbook

    libro = load_workbook(io.BytesIO(contenido_archivo), data_only=True, read_only=False)
    acumulados = defaultdict(lambda: {'definitiva': 0.0, 'brutas': 0.0})
    adhesiones = {}
    periodos = set()
    hojas_leidas = []

    for hoja in libro.worksheets:
        encabezados = {
            columna: normalizar_encabezado_proforma(hoja.cell(3, columna).value)
            for columna in range(1, min(hoja.max_column, 40) + 1)
        }

        def columna_que(predicado):
            return next((columna for columna, nombre in encabezados.items() if predicado(nombre)), None)

        columna_segmento = columna_que(lambda nombre: nombre == 'segmento')
        columna_fecha = columna_que(lambda nombre: nombre == 'fecha')
        columna_planificada = columna_que(lambda nombre: nombre == 'planificacion')
        columna_tipo = columna_que(lambda nombre: nombre == 'tipo de horas')
        columna_brutas = columna_que(lambda nombre: nombre.startswith('agentes productivos logueados'))
        if not all((columna_segmento, columna_fecha, columna_planificada, columna_tipo, columna_brutas)):
            continue

        filas_hoja = []
        segmentos_hoja = set()
        ultima_fila_datos = 3
        vacias_consecutivas = 0
        limite = min(hoja.max_row, 100000)
        for numero in range(4, limite + 1):
            fecha = hoja.cell(numero, columna_fecha).value
            if not isinstance(fecha, (datetime, date)):
                vacias_consecutivas += 1
                if ultima_fila_datos > 3 and vacias_consecutivas >= 100:
                    break
                continue
            vacias_consecutivas = 0
            ultima_fila_datos = numero
            periodo = fecha.strftime('%Y%m')
            periodos.add(periodo)
            segmento = str(hoja.cell(numero, columna_segmento).value or '').strip()
            tipo_origen = str(hoja.cell(numero, columna_tipo).value or '').strip()
            if not segmento or not tipo_origen:
                continue
            try:
                brutas = parse_numero(hoja.cell(numero, columna_brutas).value)
                planificadas = parse_numero(hoja.cell(numero, columna_planificada).value)
            except (TypeError, ValueError):
                raise ValueError(
                    f'Hoja “{hoja.title}”, fila {numero}: las horas brutas o planificadas no son numéricas.'
                )
            tipo_vh = tipo_hora_seguimiento(tipo_origen)
            clave = (normalizar_header(segmento), normalizar_header(tipo_vh))
            acumulados[clave]['campania'] = segmento
            acumulados[clave]['tipo_vh'] = tipo_vh
            acumulados[clave].setdefault('hojas', [])
            if hoja.title not in acumulados[clave]['hojas']:
                acumulados[clave]['hojas'].append(hoja.title)
            acumulados[clave]['definitiva'] += float(planificadas or 0) / 2
            acumulados[clave]['brutas'] += float(brutas or 0) / 2
            segmentos_hoja.add(normalizar_header(segmento))
            filas_hoja.append(numero)

        if not filas_hoja:
            continue
        hojas_leidas.append(hoja.title)
        adhesion = None
        for numero in range(ultima_fila_datos + 1, min(hoja.max_row, ultima_fila_datos + 30) + 1):
            for columna in range(1, min(hoja.max_column, 30) + 1):
                if normalizar_encabezado_proforma(hoja.cell(numero, columna).value) == 'indice de adhesion':
                    candidato = hoja.cell(numero, columna + 2).value
                    if isinstance(candidato, (int, float)) and math.isfinite(float(candidato)):
                        adhesion = float(candidato)
                    break
            if adhesion is not None:
                break
        if adhesion is None:
            total_brutas = sum(
                item['brutas'] for clave, item in acumulados.items()
                if clave[0] in segmentos_hoja
            )
            total_planificadas = sum(
                item['definitiva'] for clave, item in acumulados.items()
                if clave[0] in segmentos_hoja
            )
            adhesion = total_brutas / total_planificadas if total_planificadas else 0
        for segmento in segmentos_hoja:
            adhesiones[segmento] = adhesion

    if not hojas_leidas:
        raise ValueError(
            'No se encontraron hojas detalladas con Segmento, FECHA, Planificación, '
            'Agentes productivos logueados y Tipo de Horas.'
        )
    if len(periodos) != 1:
        encontrados = ', '.join(sorted(periodos)) or 'ninguno'
        raise ValueError(f'El cierre debe contener un solo período; se detectaron: {encontrados}.')
    for (segmento, _), item in acumulados.items():
        item['adh'] = adhesiones.get(segmento)
    return next(iter(periodos)), dict(acumulados), hojas_leidas


def detalle_cierre_trafico(cierre):
    return [
        {
            'hoja': ', '.join(origen.get('hojas') or []),
            'brutas_con_tope': origen.get('brutas_con_tope'),
            'campania': origen.get('campania'), 'tipo_vh': origen.get('tipo_vh'),
            'planificadas': round(float(origen.get('definitiva') or 0), 6),
            'brutas': round(float(origen.get('brutas') or 0), 6),
            'adh': round(float(origen.get('adh') or 0), 8),
        }
        for _, origen in sorted(cierre.items())
    ]


def aplicar_cierre_guardado_personal(contenido, cierre_guardado, proformas):
    """Cruza un cierre ya leído con una Proforma definitiva y completa el Auxiliar."""
    cierre = {
        (normalizar_header(item.get('campania')), normalizar_header(item.get('tipo_vh'))): {
            'campania': item.get('campania'), 'tipo_vh': item.get('tipo_vh'),
            'definitiva': item.get('planificadas'), 'brutas': item.get('brutas'),
            'brutas_con_tope': item.get('brutas_con_tope'),
            'adh': item.get('adh'),
        }
        for item in cierre_guardado.get('detalle') or []
        if item.get('campania') and item.get('tipo_vh')
    }
    proformas_por_clave = defaultdict(list)
    for item in proformas:
        clave = (normalizar_header(item.segmento), normalizar_header(tipo_hora_seguimiento(item.tipo_hora)))
        proformas_por_clave[clave].append(item)
    coincidencias = set(cierre) & set(proformas_por_clave)
    tipos_coincidentes = {
        item.tipo_proforma for clave in coincidencias for item in proformas_por_clave[clave]
    }
    tipos_periodo = {item.tipo_proforma for item in proformas}
    if len(tipos_coincidentes) == 1:
        tipo_proforma = next(iter(tipos_coincidentes))
    elif not tipos_coincidentes and len(tipos_periodo) == 1:
        tipo_proforma = next(iter(tipos_periodo))
    else:
        return {}, {}, None, [
            'No se pudo identificar un único tipo de Proforma con los nombres del cierre.',
            'Verifique que campaña y tipo de hora pertenezcan a una sola Proforma.',
        ]
    objetivo = {
        clave for clave, items in proformas_por_clave.items()
        if any(item.tipo_proforma == tipo_proforma for item in items)
    }
    if tipo_proforma == 'Soporte' and any(
        item.tipo_proforma == tipo_proforma and item.fdv == FDV_PROFORMA_SOPORTE_CAT
        for item in proformas
    ):
        # El cierre CAT abrevia Isla Especializada Móvil y trae líneas sin
        # facturación en esta Proforma junto con el detalle de sus campañas.
        for clave in list(cierre.keys() - objetivo):
            segmento, tipo = clave
            destino = ('isla especializada movil', tipo)
            if segmento == 'especializada movil' and destino in objetivo and destino not in cierre:
                cierre[destino] = cierre.pop(clave)
            elif segmento == 'soporte' and {
                ('soporte conectividad', tipo), ('soporte entretenimiento', tipo),
            } <= objetivo:
                cierre.pop(clave)
            elif segmento == 'provision' and ('provision digital', tipo) in objetivo:
                cierre.pop(clave)
    sobrantes = sorted(set(cierre) - objetivo)
    faltantes = sorted(objetivo - set(cierre))
    errores = []
    for segmento, tipo in sobrantes[:15]:
        errores.append(
            f'El cierre contiene “{cierre[(segmento, tipo)]["campania"]} / {cierre[(segmento, tipo)]["tipo_vh"]}”, '
            'pero no existe con ese nombre y tipo de hora en la Proforma definitiva.'
        )
    for segmento, tipo in faltantes[:15]:
        item = next(item for item in proformas_por_clave[(segmento, tipo)] if item.tipo_proforma == tipo_proforma)
        errores.append(
            f'La Proforma contiene “{item.segmento} / {tipo_hora_seguimiento(item.tipo_hora)}”, '
            'pero no aparece en el cierre.'
        )
    if errores:
        errores.append('Corrija los nombres para que campaña y tipo de hora coincidan exactamente.')
        return {}, {}, tipo_proforma, errores
    ajustes = contenido.setdefault('ajustes_auxiliar_horas', {})
    anteriores, posteriores = {}, {}
    periodo = str(cierre_guardado.get('periodo') or '')
    for clave in sorted(objetivo):
        origen = cierre[clave]
        item = next(item for item in proformas_por_clave[clave] if item.tipo_proforma == tipo_proforma)
        clave_ajuste = clave_horas_auxiliar_personal(
            periodo, item.negocio, item.segmento, tipo_hora_seguimiento(item.tipo_hora),
        )
        anteriores[clave_ajuste] = ajustes.get(clave_ajuste)
        nuevo = {
            **(ajustes.get(clave_ajuste) or {}),
            'periodo': periodo, 'grupo': item.negocio, 'campania': item.segmento,
            'tipo_vh': tipo_hora_seguimiento(item.tipo_hora),
            'proyectada': float(item.total_horas or 0),
            'definitiva': round(float(origen.get('definitiva') or 0), 6),
            'brutas_con_tope': origen.get('brutas_con_tope'),
            'brutas': round(float(origen.get('brutas') or 0), 6),
            'adh': round(float(origen.get('adh') or 0), 8),
        }
        ajustes[clave_ajuste] = nuevo
        posteriores[clave_ajuste] = nuevo
    cierre_guardado['tipo_proforma'] = tipo_proforma
    cierre_guardado['estado'] = 'Aplicado'
    contenido.pop('periodos_definitivos_auxiliar', None)
    contenido.pop('cierres_auxiliar', None)
    return anteriores, posteriores, tipo_proforma, []


@main_bp.route('/api/seguimiento-personal/cierres-trafico', methods=['GET'])
@login_requerido
def api_cierres_trafico_personal():
    importacion_id = request.args.get('importacion_id', type=int)
    importacion = db.session.get(SeguimientoPersonalImportacion, importacion_id) if importacion_id else SeguimientoPersonalImportacion.query.order_by(
        SeguimientoPersonalImportacion.creado_en.desc(), SeguimientoPersonalImportacion.id.desc(),
    ).first()
    if not importacion:
        return jsonify({'success': True, 'importacion': None, 'cierres': []})
    contenido = contenido_seguimiento_personal(importacion)
    cierres = sorted(
        contenido.get('cierres_trafico_importados') or [],
        key=lambda item: (str(item.get('periodo') or ''), str(item.get('fecha') or '')),
        reverse=True,
    )
    return jsonify({'success': True, 'importacion': importacion.to_dict(), 'cierres': cierres})


@main_bp.route('/api/seguimiento-personal/cierre-trafico/importar', methods=['POST'])
@carga_requerida
def api_importar_cierre_trafico_personal():
    importacion_id = request.form.get('importacion_id')
    importacion = db.session.get(SeguimientoPersonalImportacion, int(importacion_id)) if str(importacion_id or '').isdigit() else None
    if not importacion:
        return jsonify({'success': False, 'errores': ['Seleccione primero la configuración de seguimiento Personal.']}), 400
    tipo_seleccionado = str(request.form.get('tipo_proforma') or '').strip()
    if tipo_seleccionado and tipo_seleccionado not in TIPOS_PROFORMA_PERSONAL:
        return jsonify({'success': False, 'errores': ['Seleccione un tipo de Proforma válido.']}), 400
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename:
        return jsonify({'success': False, 'errores': ['Seleccione el archivo de cierre de tráfico.']}), 400
    if not archivo.filename.lower().endswith('.xlsx'):
        return jsonify({'success': False, 'errores': ['El cierre de tráfico debe ser un archivo .xlsx.']}), 400
    contenido_archivo = archivo.read()
    if not contenido_archivo:
        return jsonify({'success': False, 'errores': ['El archivo de cierre de tráfico está vacío.']}), 400
    if len(contenido_archivo) > 20 * 1024 * 1024:
        return jsonify({'success': False, 'errores': ['El cierre de tráfico supera el máximo de 20 MB.']}), 400
    try:
        from app.cierre_trafico_cat import leer_cierre_cat
        nativo = leer_cierre_cat(contenido_archivo, normalizar_header, tipo_hora_seguimiento)
        if nativo:
            periodo, lotes = nativo
            if tipo_seleccionado and tipo_seleccionado not in {tipo for tipo, _, _ in lotes}:
                raise ValueError('El archivo pertenece a otro grupo de Proforma.')
        else:
            periodo, cierre, hojas = extraer_cierre_trafico_personal(contenido_archivo)
            lotes = [(tipo_seleccionado, cierre, hojas)]
    except Exception as error:
        current_app.logger.warning('Cierre de tráfico rechazado: %s', error)
        return jsonify({'success': False, 'errores': [
            f'No se pudo interpretar el cierre: {error}',
            'Use el archivo original de cierre, sin cambiar los encabezados ni protegerlo con contraseña.',
        ]}), 400

    resultados = []
    for tipo, cierre, hojas in lotes:
        resultado = guardar_lote_cierre_personal(importacion, archivo.filename, periodo, tipo, cierre, hojas)
        if not resultado['success']:
            db.session.rollback()
            return jsonify(resultado), 400
        resultados.append(resultado)
    db.session.commit()
    if len(resultados) == 1:
        return jsonify(resultados[0])
    return jsonify({
        'success': True, 'periodo': periodo, 'tipo_proforma': None,
        'aplicado': all(r['aplicado'] for r in resultados),
        'mensaje': ' '.join(f"{r['tipo_proforma']}: {r['mensaje']}" for r in resultados),
        'advertencias': [aviso for r in resultados for aviso in r['advertencias']],
        'lotes': resultados,
    })


def guardar_lote_cierre_personal(importacion, nombre_archivo, periodo, tipo_seleccionado, cierre, hojas):
    contenido = contenido_seguimiento_personal(importacion)
    cierres = contenido.setdefault('cierres_trafico_importados', [])
    cierres_anteriores = list(cierres)
    cierre_guardado = {
        'archivo': nombre_archivo[:255], 'periodo': periodo,
        'tipo_proforma': tipo_seleccionado or None, 'filas': len(cierre),
        'hojas': hojas, 'fecha': datetime.utcnow().isoformat(),
        'detalle': detalle_cierre_trafico(cierre),
        'estado': 'Pendiente de Proforma definitiva',
    }
    proformas = ProformaPersonal.query.filter_by(periodo=periodo, estado_proforma='Definitiva').order_by(
        ProformaPersonal.tipo_proforma, ProformaPersonal.segmento, ProformaPersonal.tipo_hora,
    ).all()
    anteriores, posteriores, tipo_proforma, errores_match = {}, {}, None, []
    proformas_objetivo = [item for item in proformas if not tipo_seleccionado or item.tipo_proforma == tipo_seleccionado]
    if not tipo_seleccionado and not any(
        (normalizar_header(item.segmento), normalizar_header(tipo_hora_seguimiento(item.tipo_hora))) in cierre
        for item in proformas_objetivo
    ):
        proformas_objetivo = []
    if proformas_objetivo:
        anteriores, posteriores, tipo_proforma, errores_match = aplicar_cierre_guardado_personal(
            contenido, cierre_guardado, proformas_objetivo,
        )
    tipo_proforma = tipo_proforma or tipo_seleccionado or None
    # Un cierre pendiente sin selección explícita sólo reemplaza otro cierre
    # cuando tiene exactamente las mismas campañas y jornadas.
    claves_nuevas = set(cierre)
    def es_mismo_cierre(item):
        if str(item.get('periodo') or '') != periodo:
            return False
        tipo_anterior = item.get('tipo_proforma')
        if tipo_proforma and tipo_anterior:
            return tipo_proforma == tipo_anterior
        claves_anteriores = {(normalizar_header(fila.get('campania')), normalizar_header(fila.get('tipo_vh')))
                             for fila in item.get('detalle') or []}
        return bool(claves_nuevas) and claves_nuevas == claves_anteriores
    if errores_match and any(es_mismo_cierre(item) and item.get('estado') == 'Aplicado' for item in cierres):
        return {'success': False, 'errores': errores_match}
    cierres[:] = [item for item in cierres if not es_mismo_cierre(item)]
    cierres.append(cierre_guardado)
    importacion.contenido_hojas = zlib.compress(
        json.dumps(contenido, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 9,
    )
    aplicado = bool(posteriores) and not errores_match
    movimiento_cierre = registrar_historial(
        'importacion', 'seguimiento_personal_cierre', str(importacion.id),
        f'Cierre de tráfico {periodo}: {len(cierre_guardado["detalle"])} fila(s) de control ({"aplicado" if aplicado else "pendiente"})',
        antes={
            'importacion_id': importacion.id, 'ajustes': anteriores,
            'lotes_reemplazados': [item for item in cierres_anteriores if es_mismo_cierre(item)],
            'cierres_trafico_importados': cierres_anteriores,
        },
        despues={
            'importacion_id': importacion.id, 'ajustes': posteriores,
            'lotes_modificados': [cierre_guardado],
            'cierres_trafico_importados': list(cierres),
        },
        detalle=f'Archivo “{nombre_archivo[:120]}”. Queda disponible para cruzar con la Proforma definitiva del mismo período.',
    )
    db.session.flush()
    resultado_dashboard = None
    if aplicado:
        resultado_dashboard = sincronizar_proforma_definitiva_dashboard(importacion, periodo, tipo_proforma, movimiento_cierre.id)
    db.session.flush()
    mes = f'{periodo[4:]}/{periodo[:4]}'
    return {
        'success': True,
        'mensaje': (
            (f'Cierre cargado para {mes} y aplicado a la Proforma definitiva. ' +
             ('Dashboard actualizado.' if resultado_dashboard['estado'] == 'actualizado' else
              'Dashboard pendiente: ' + ' | '.join(resultado_dashboard['errores'][:3]))) if aplicado else
            f'Cierre cargado para {mes}. Quedó pendiente y se aplicará automáticamente cuando importe la Proforma como Definitiva.'
        ),
        'periodo': periodo,
        'tipo_proforma': tipo_proforma,
        'filas': len(cierre_guardado['detalle']),
        'aplicado': aplicado,
        'advertencias': errores_match,
        'dashboard': resultado_dashboard,
        'cierre': cierres[-1],
    }


@main_bp.route('/api/seguimiento-personal/auxiliar-horas', methods=['POST'])
@carga_requerida
def api_guardar_horas_auxiliar_personal():
    data = request.get_json(silent=True) or {}
    importacion_id = data.get('importacion_id')
    importacion = db.session.get(SeguimientoPersonalImportacion, importacion_id) if str(importacion_id or '').isdigit() else None
    if not importacion:
        return jsonify({'success': False, 'errores': ['La configuración de seguimiento ya no existe']}), 404

    periodo = periodo_valor_seguimiento(data.get('periodo'))
    grupo = str(data.get('grupo') or '').strip()
    campania = str(data.get('campania') or '').strip()
    tipo_vh = str(data.get('tipo_vh') or '').strip()
    if not periodo or not grupo or not campania or not tipo_vh:
        return jsonify({'success': False, 'errores': ['No se pudo identificar la fila a guardar']}), 400

    def valor_numero(nombre, permite_negativo=False):
        valor = data.get(nombre)
        if valor is None or str(valor).strip() == '':
            return None
        texto = str(valor).strip().replace(' ', '')
        if ',' in texto and '.' in texto:
            texto = texto.replace('.', '').replace(',', '.')
        elif ',' in texto:
            texto = texto.replace(',', '.')
        elif '.' in texto:
            partes = texto.split('.')
            if len(partes) > 1 and 1 <= len(partes[0]) <= 3 and all(len(parte) == 3 for parte in partes[1:]):
                texto = ''.join(partes)
        try:
            numero = float(texto)
        except ValueError:
            raise ValueError(f'El valor de horas {nombre} no es válido')
        if not math.isfinite(numero):
            raise ValueError('Las horas deben ser un número finito')
        if numero < 0 and not permite_negativo:
            raise ValueError('Las horas no pueden ser negativas')
        return numero

    try:
        proyectada = valor_numero('proyectada')
        planificadas_plp = valor_numero('planificadas_plp')
        definitiva = valor_numero('definitiva')
        brutas = valor_numero('brutas')
        porcentaje_adh = valor_numero('adh', permite_negativo=True)
        adhesion = porcentaje_adh / 100 if porcentaje_adh is not None else None
    except ValueError as error:
        return jsonify({'success': False, 'errores': [str(error)]}), 400

    contenido = contenido_seguimiento_personal(importacion)
    ajustes = contenido.setdefault('ajustes_auxiliar_horas', {})
    clave = clave_horas_auxiliar_personal(periodo, grupo, campania, tipo_vh)
    anterior = dict(ajustes.get(clave) or {})
    cambios = {
        'periodo': periodo, 'grupo': grupo, 'campania': campania, 'tipo_vh': tipo_vh,
    }
    for campo, valor in [('planificadas_plp', planificadas_plp), ('proyectada', proyectada),
                         ('definitiva', definitiva), ('brutas', brutas), ('adh', adhesion)]:
        if campo in data:
            cambios[campo] = valor
    ajustes[clave] = {**anterior, **cambios}
    if any(k in cambios and cambios[k] != anterior.get(k) for k in ('brutas', 'definitiva')):
        ajustes[clave].pop('brutas_con_tope', None)
    cierre_campania = any(
        item.get('periodo') == periodo
        and normalizar_header(item.get('grupo')) == normalizar_header(grupo)
        and normalizar_header(item.get('campania')) == normalizar_header(campania)
        and item.get('definitiva') is not None
        for item in ajustes.values()
    )
    contenido.pop('periodos_definitivos_auxiliar', None)
    importacion.contenido_hojas = zlib.compress(
        json.dumps(contenido, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 9,
    )
    actualizaciones_dashboard = sincronizar_definitivas_por_ajustes(importacion, [cambios])
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': 'Horas guardadas' + ('. Dashboard actualizado.' if any(item['estado'] == 'actualizado' for item in actualizaciones_dashboard) else ''),
        'estado': 'Definitiva' if cierre_campania or periodo in periodos_definitivos_seguimiento(contenido) else 'Proyectada',
        'dashboard': actualizaciones_dashboard,
    })


@main_bp.route('/api/seguimiento-personal/auxiliar-horas/lote', methods=['POST'])
@carga_requerida
def api_guardar_lote_horas_auxiliar_personal():
    data = request.get_json(silent=True) or {}
    importacion_id = data.get('importacion_id')
    importacion = db.session.get(SeguimientoPersonalImportacion, importacion_id) if str(importacion_id or '').isdigit() else None
    if not importacion:
        return jsonify({'success': False, 'errores': ['La configuración de seguimiento ya no existe']}), 404
    entradas = data.get('filas')
    if not isinstance(entradas, list) or not entradas:
        return jsonify({'success': False, 'errores': ['No hay cambios para guardar']}), 400

    def numero_entrada(valor, nombre, permite_negativo=False):
        if valor is None or str(valor).strip() == '':
            return None
        texto = str(valor).strip().replace(' ', '')
        if ',' in texto and '.' in texto:
            texto = texto.replace('.', '').replace(',', '.')
        elif ',' in texto:
            texto = texto.replace(',', '.')
        elif '.' in texto:
            partes = texto.split('.')
            if len(partes) > 1 and 1 <= len(partes[0]) <= 3 and all(len(parte) == 3 for parte in partes[1:]):
                texto = ''.join(partes)
        try:
            numero = float(texto)
        except ValueError:
            raise ValueError(f'El valor de {nombre} no es válido')
        if not math.isfinite(numero):
            raise ValueError(f'El valor de {nombre} debe ser un número finito')
        if numero < 0 and not permite_negativo:
            raise ValueError(f'{nombre} no puede ser negativo')
        return numero

    contenido = contenido_seguimiento_personal(importacion)
    ajustes = contenido.setdefault('ajustes_auxiliar_horas', {})
    try:
        for entrada in entradas:
            periodo = periodo_valor_seguimiento(entrada.get('periodo'))
            grupo = str(entrada.get('grupo') or '').strip()
            campania = str(entrada.get('campania') or '').strip()
            tipo_vh = str(entrada.get('tipo_vh') or '').strip()
            if not periodo or not grupo or not campania or not tipo_vh:
                raise ValueError('No se pudo identificar una de las filas modificadas')
            porcentaje_adh = numero_entrada(entrada.get('adh'), '% ADH', permite_negativo=True)
            clave = clave_horas_auxiliar_personal(periodo, grupo, campania, tipo_vh)
            cambio = {
                'periodo': periodo, 'grupo': grupo, 'campania': campania, 'tipo_vh': tipo_vh,
            }
            for campo, etiqueta in [('planificadas_plp', 'Horas planificadas PLP'),
                                    ('proyectada', 'Horas proyectadas'), ('definitiva', 'Horas definitivas'),
                                    ('brutas', 'Horas brutas')]:
                if campo in entrada:
                    cambio[campo] = numero_entrada(entrada[campo], etiqueta)
            if 'adh' in entrada:
                cambio['adh'] = porcentaje_adh / 100 if porcentaje_adh is not None else None
            anterior = ajustes.get(clave) or {}
            ajustes[clave] = {**anterior, **cambio}
            if any(k in cambio and cambio[k] != anterior.get(k) for k in ('brutas', 'definitiva')):
                ajustes[clave].pop('brutas_con_tope', None)
    except ValueError as error:
        return jsonify({'success': False, 'errores': [str(error)]}), 400

    contenido.pop('periodos_definitivos_auxiliar', None)
    importacion.contenido_hojas = zlib.compress(
        json.dumps(contenido, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 9,
    )
    actualizaciones_dashboard = sincronizar_definitivas_por_ajustes(importacion, entradas)
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'{len(entradas)} fila(s) actualizada(s) en una sola carga' + (
            '. Dashboard actualizado.' if any(item['estado'] == 'actualizado' for item in actualizaciones_dashboard) else
            '. Dashboard pendiente: ' + ' | '.join(actualizaciones_dashboard[0]['errores'][:3]) if actualizaciones_dashboard else ''
        ),
        'cantidad': len(entradas),
        'dashboard': actualizaciones_dashboard,
    })


@main_bp.route('/api/seguimiento-personal/aux-normalizacion/lote', methods=['POST'])
@carga_requerida
def api_guardar_lote_aux_normalizacion_personal():
    data = request.get_json(silent=True) or {}
    importacion_id = data.get('importacion_id')
    importacion = db.session.get(SeguimientoPersonalImportacion, importacion_id) if str(importacion_id or '').isdigit() else None
    if not importacion:
        return jsonify({'success': False, 'errores': ['La configuración de seguimiento ya no existe']}), 404
    entradas = data.get('filas')
    if not isinstance(entradas, list) or not entradas:
        return jsonify({'success': False, 'errores': ['No hay correspondencias para guardar']}), 400

    contenido = contenido_seguimiento_personal(importacion)
    ajustes = contenido.setdefault('ajustes_aux_normalizacion', {})
    antes = {}
    guardadas = 0
    for entrada in entradas:
        origen = str(entrada.get('origen') or '').strip()
        if not origen:
            return jsonify({'success': False, 'errores': ['No se pudo identificar una de las campañas de origen']}), 400
        clave = normalizar_header(origen)
        antes[clave] = ajustes.get(clave)
        ajuste = {**(antes[clave] or {}), 'origen': origen}
        if 'jefatura' in entrada:
            jefe = normalizar_jefe_site(entrada.get('jefatura')) or ''
            ajuste['jefatura'] = jefe
            ajuste['jefatura_manual'] = True
        for campo in ('segmento', 'tipo_negocio', 'proforma'):
            valor = str(entrada.get(campo) or '').strip()
            ajuste[campo] = valor
        ajuste['proforma'] = proforma_aux_personal(origen, ajuste['proforma'])
        anterior = antes[clave] or {}
        revision_previa = anterior.get('segmento_revisado', bool(anterior.get('segmento')))
        ajuste['segmento_revisado'] = bool(ajuste['segmento'] and (
            entrada.get('confirmar_segmento') is True or revision_previa
        ))
        ajustes[clave] = ajuste
        guardadas += 1

    importacion.contenido_hojas = zlib.compress(
        json.dumps(contenido, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 9,
    )
    registrar_historial(
        'edicion', 'seguimiento_personal_aux', str(importacion.id),
        f'Aux Personal: {guardadas} correspondencia(s) actualizada(s)',
        antes=antes,
        despues={clave: ajustes.get(clave) for clave in antes},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'{guardadas} correspondencia(s) guardada(s). Base objetivo Masivo y la hoja anual fueron recalculadas.',
        'cantidad': guardadas,
    })


@main_bp.route('/api/seguimiento-personal/<int:importacion_id>/descargar', methods=['GET'])
@login_requerido
def api_descargar_seguimiento_personal(importacion_id):
    importacion = db.session.get(SeguimientoPersonalImportacion, importacion_id)
    if not importacion:
        return jsonify({'success': False, 'errores': ['La importación ya no existe']}), 404
    return send_file(
        io.BytesIO(importacion.contenido_xlsx),
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=importacion.archivo,
    )


@main_bp.route('/api/seguimiento-personal/importar', methods=['POST'])
@carga_requerida
def api_importar_seguimiento_personal():
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename:
        return jsonify({'success': False, 'errores': ['Seleccione el archivo de seguimiento Personal']}), 400
    if not archivo.filename.lower().endswith('.xlsx'):
        return jsonify({'success': False, 'errores': ['El seguimiento debe ser un archivo .xlsx']}), 400
    contenido = archivo.read()
    if not contenido:
        return jsonify({'success': False, 'errores': ['El archivo está vacío']}), 400
    if len(contenido) > 25 * 1024 * 1024:
        return jsonify({'success': False, 'errores': ['El archivo supera el máximo de 25 MB']}), 400
    try:
        from openpyxl import load_workbook
        libro_formulas = load_workbook(io.BytesIO(contenido), data_only=False, read_only=False)
        libro_valores = load_workbook(io.BytesIO(contenido), data_only=True, read_only=False)
    except Exception:
        return jsonify({'success': False, 'errores': ['No se pudo leer el archivo Excel']}), 400

    nombres_reales = {normalizar_header(nombre): nombre for nombre in libro_formulas.sheetnames}
    hojas_requeridas = hojas_seguimiento_personal()
    faltantes = [nombre for nombre in hojas_requeridas.values() if normalizar_header(nombre) not in nombres_reales]
    if faltantes:
        return jsonify({'success': False, 'errores': [f'Faltan las hojas requeridas: {", ".join(faltantes)}']}), 400

    hojas = {}
    total_filas = 0
    total_formulas = 0
    total_advertencias = 0
    for clave, nombre_esperado in hojas_requeridas.items():
        nombre_real = nombres_reales[normalizar_header(nombre_esperado)]
        hoja = extraer_hoja_seguimiento(libro_formulas[nombre_real], libro_valores[nombre_real])
        hojas[clave] = hoja
        total_filas += hoja['cantidad_filas']
        total_formulas += hoja['cantidad_formulas']
        total_advertencias += len(hoja['referencias_rotas'])

    fechas = []
    nombre_hoja_anual = str(current_app.config['PLP_BASE_YEAR'])
    hoja_2026 = libro_formulas[nombres_reales[normalizar_header(nombre_hoja_anual)]]
    for fila in range(2, hoja_2026.max_row + 1):
        # La columna C es "Mes Facturado"; la E puede contener meses de servicio anteriores.
        valor = hoja_2026.cell(fila, 3).value
        if isinstance(valor, (datetime, date)):
            fechas.append(valor)
    periodo_referencia = ''
    if fechas:
        meses = ('ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic')
        minimo, maximo = min(fechas), max(fechas)
        periodo_referencia = f'{meses[minimo.month - 1]}-{str(minimo.year)[-2:]} a {meses[maximo.month - 1]}-{str(maximo.year)[-2:]}'

    paquete = {'version': 1, 'hojas': hojas}
    importacion = SeguimientoPersonalImportacion(
        archivo=archivo.filename[:255],
        periodo_referencia=periodo_referencia,
        contenido_hojas=zlib.compress(json.dumps(paquete, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 9),
        contenido_xlsx=contenido,
        cantidad_hojas=len(hojas),
        cantidad_filas=total_filas,
        cantidad_formulas=total_formulas,
        advertencias=total_advertencias,
        usuario_id=usuario_actual().id if usuario_actual() else None,
    )
    db.session.add(importacion)
    db.session.flush()
    resumen = f'Seguimiento Personal “{archivo.filename[:120]}”: {len(hojas)} hojas, {total_filas} filas y {total_formulas} fórmulas'
    registrar_historial(
        'importacion', 'seguimiento_personal', str(importacion.id), resumen,
        antes=None, despues=importacion.to_dict(),
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'Archivo registrado: {len(hojas)} hojas y {total_formulas} fórmulas preservadas',
        'importacion': importacion.to_dict(),
    })


@main_bp.route('/api/carga-datos-personal', methods=['POST'])
@carga_requerida
def api_guardar_carga_datos_personal():
    """Guarda la carga Personal con la transacción validada del editor PLP."""
    return api_edicion_masiva_proyecciones_plp.__wrapped__()


@main_bp.route('/api/proyecciones-plp/template', methods=['GET'])
@login_requerido
def api_template_proyecciones_plp():
    year = int(request.args.get('year') or anio_operativo())
    meses = [item['value'] for item in opciones_meses_proyeccion(year)]
    registros = ProyeccionMatriz.query.filter(
        ProyeccionMatriz.mes.in_(meses),
        ProyeccionMatriz.tipo_plp.isnot(None),
        ProyeccionMatriz.tipo_plp != '',
    ).order_by(ProyeccionMatriz.mes, ProyeccionMatriz.tipo_plp, ProyeccionMatriz.campania).all()
    rows = [[registro.tipo_plp, etiqueta_mes_proyeccion(registro.mes), registro.campania, registro.horas_requeridas or 0, registro.carga_semanal or 'L a V', registro.carga_horaria or 6, registro.porcentaje_cumplimiento or 0] for registro in registros]
    if not rows:
        rows = [['Personal', f'ene-{str(year)[-2:]}', 'MÓVIL TELEFÓNICO', '', 'L a V', 6, 100]]
    contenido = crear_xlsx(['Clasificación PLP', 'MES', 'CAMPAÑA', 'HORAS', 'Carga semanal', 'Horas jornada', '% cumplimiento'], rows)
    return Response(
        contenido,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename="proyecciones_plp_{year}.xlsx"'},
    )


def filas_plp_desde_libro_operativo(contenido, year):
    """Lee los valores reales del auxiliar Personal, incluidos decimales ocultos."""
    from openpyxl import load_workbook

    libro = load_workbook(io.BytesIO(contenido), data_only=True, read_only=True)
    if 'Desglose HORAS PERSONAL' not in libro.sheetnames:
        libro.close()
        return None

    por_tipo = {normalizar_header(tipo): tipo for tipo in SERVICIOS_PERSONAL}
    horas_proyectadas_por_tipo = defaultdict(float)
    if 'Matriz' in libro.sheetnames:
        for fila in libro['Matriz'].iter_rows(min_row=3, values_only=True):
            fecha = fila[5] if len(fila) > 5 else None
            nombre_tipo = re.sub(
                r'\s+nocturnos?$', '', normalizar_header(fila[3] if len(fila) > 3 else ''),
            )
            tipo = por_tipo.get(nombre_tipo)
            if not tipo or getattr(fecha, 'year', None) != year:
                continue
            proyectadas = fila[11] if len(fila) > 11 else None
            if isinstance(proyectadas, (int, float)):
                horas_proyectadas_por_tipo[(tipo, fecha.strftime('%Y-%m'))] += float(proyectadas)

    auxiliares = []
    horas_auxiliares_por_tipo = defaultdict(float)
    formas_por_tipo = defaultdict(set)
    for fila in libro['Desglose HORAS PERSONAL'].iter_rows(min_row=2, values_only=True):
        tipo = por_tipo.get(normalizar_header(fila[0] if len(fila) > 0 else ''))
        fecha = fila[1] if len(fila) > 1 else None
        campania = str(fila[2] or '').strip() if len(fila) > 2 else ''
        horas = fila[3] if len(fila) > 3 else None
        try:
            horas_numericas = parse_numero(horas) if horas not in (None, '') else 0
        except (TypeError, ValueError):
            horas_numericas = None
        if (
            getattr(fecha, 'year', None) != year or not tipo
            or horas_numericas in (None, 0)
        ):
            continue
        mes = fecha.strftime('%Y-%m')
        formas_por_tipo[(tipo, mes)].add('campaña' if campania else 'negocio')
        if not campania:
            campania = f'{tipo} (total negocio)'
        auxiliares.append((tipo, mes, campania, horas_numericas))
        horas_auxiliares_por_tipo[(tipo, mes)] += horas_numericas

    libro.close()
    mixtas = [f'{tipo} en {mes}' for (tipo, mes), formas in formas_por_tipo.items() if len(formas) > 1]
    if mixtas:
        raise ValueError(f'El desglose PLP mezcla totales por negocio y campañas para {", ".join(mixtas)}')

    cumplimientos = {
        clave: horas_proyectadas_por_tipo.get(clave, horas) / horas * 100 if horas else 100
        for clave, horas in horas_auxiliares_por_tipo.items()
    }
    filas = [['Clasificación PLP', 'MES', 'CAMPAÑA', 'HORAS', 'Carga semanal', 'Horas jornada', '% cumplimiento']]
    filas.extend([
        [tipo, mes, campania, horas, 'L a V', 6, cumplimientos.get((tipo, mes), 100)]
        for tipo, mes, campania, horas in auxiliares
    ])
    return filas


@main_bp.route('/api/proyecciones-plp/importar', methods=['POST'])
@carga_requerida
def api_importar_proyecciones_plp():
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename:
        return jsonify({'success': False, 'errores': ['Seleccione el archivo anual de PLP']}), 400
    try:
        year = int(request.form.get('year') or anio_operativo())
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['El año no es válido']}), 400
    nombre = archivo.filename.lower()
    contenido = archivo.read()
    libro_operativo = False
    try:
        if nombre.endswith('.xlsx'):
            filas = filas_plp_desde_libro_operativo(contenido, year)
            libro_operativo = filas is not None
            if filas is None:
                filas = filas_desde_xlsx(contenido)
        elif nombre.endswith('.csv'):
            filas = filas_desde_csv(decodificar_texto_importacion(contenido))
        else:
            return jsonify({'success': False, 'errores': ['Use un archivo .xlsx o .csv']}), 400
    except ValueError as exc:
        return jsonify({'success': False, 'errores': [str(exc)]}), 400
    except Exception:
        return jsonify({'success': False, 'errores': ['No se pudo leer el archivo PLP']}), 400
    if len(filas) < 2:
        return jsonify({'success': False, 'errores': ['El archivo no contiene filas para importar']}), 400

    headers = [normalizar_header(celda) for celda in filas[0]]
    indices_campania = [indice for indice, header in enumerate(headers) if header in ('campana', 'campania')]
    indice_tipo_explicito = next((i for i, h in enumerate(headers) if h in ('clasificacion plp', 'tipo plp', 'plp')), None)
    indice_tipo = indice_tipo_explicito if indice_tipo_explicito is not None else (indices_campania[0] if indices_campania else None)
    indice_nombre = indices_campania[-1] if indices_campania and indices_campania[-1] != indice_tipo else next((i for i, h in enumerate(headers) if h in ('nombre campana', 'nombre campania', 'servicio')), None)
    indice_mes = next((i for i, h in enumerate(headers) if h == 'mes'), None)
    indice_horas = next((i for i, h in enumerate(headers) if h in ('horas', 'hs')), None)
    indice_carga = next((i for i, h in enumerate(headers) if h == 'carga semanal'), None)
    indice_jornada = next((i for i, h in enumerate(headers) if h in ('horas jornada', 'jornada laboral')), None)
    indice_cumplimiento = next((i for i, h in enumerate(headers) if 'cumplimiento' in h), None)
    if None in (indice_tipo, indice_nombre, indice_mes, indice_horas):
        return jsonify({'success': False, 'errores': ['Se esperan las columnas Clasificación PLP, MES, CAMPAÑA y HORAS']}), 400

    por_tipo = {normalizar_header(tipo): tipo for tipo in SERVICIOS_PERSONAL}
    errores = []
    entradas = []
    for numero_fila, fila in enumerate(filas[1:], start=2):
        if not any(str(celda or '').strip() for celda in fila):
            continue
        celda = lambda indice: fila[indice] if indice < len(fila) else ''
        tipo = por_tipo.get(normalizar_header(celda(indice_tipo)))
        mes = mes_plp_importado(celda(indice_mes), year)
        campania = str(celda(indice_nombre) or '').strip()
        try:
            horas = parse_numero(celda(indice_horas))
        except ValueError:
            horas = -1
        carga_semanal = normalizar_carga_semanal(celda(indice_carga) if indice_carga is not None else 'L a V')
        try:
            carga_horaria = parse_numero(celda(indice_jornada)) if indice_jornada is not None and celda(indice_jornada) not in (None, '') else 6
        except ValueError:
            carga_horaria = 0
        try:
            cumplimiento = parse_numero(celda(indice_cumplimiento)) if indice_cumplimiento is not None and celda(indice_cumplimiento) not in (None, '') else 100
            # Excel almacena una celda con formato 98% como 0.98.
            if not libro_operativo and indice_cumplimiento is not None and 0 < cumplimiento <= 1:
                cumplimiento *= 100
        except ValueError:
            cumplimiento = -1
        if not tipo:
            errores.append(f'Fila {numero_fila}: clasificación PLP no válida')
        elif not mes:
            errores.append(f'Fila {numero_fila}: el mes no pertenece a {year}')
        elif not campania:
            errores.append(f'Fila {numero_fila}: falta el nombre de campaña')
        elif horas < 0:
            errores.append(f'Fila {numero_fila}: horas no válidas')
        elif carga_horaria <= 0:
            errores.append(f'Fila {numero_fila}: jornada laboral no válida')
        elif cumplimiento < 0:
            errores.append(f'Fila {numero_fila}: porcentaje de cumplimiento no válido')
        else:
            entradas.append((tipo, mes, campania, horas, carga_semanal, carga_horaria, cumplimiento))
    if errores:
        return jsonify({'success': False, 'errores': errores[:30]}), 400
    if not entradas:
        return jsonify({'success': False, 'errores': ['No se encontraron filas PLP válidas']}), 400

    claves_entradas = set()
    for tipo, mes, campania, *_ in entradas:
        clave = (tipo, mes, normalizar_header(campania))
        if clave in claves_entradas:
            return jsonify({'success': False, 'errores': [
                f'La campaña “{campania}” está repetida para {tipo} en {mes}'
            ]}), 400
        claves_entradas.add(clave)

    antes = []
    guardadas = []
    eliminadas = []
    actualizadas = 0
    creadas = 0
    feriados = fechas_feriadas_activas(year)
    if libro_operativo:
        meses_importados = sorted({entrada[1] for entrada in entradas})
        existentes_mes = ProyeccionMatriz.query.filter(
            ProyeccionMatriz.year == year,
            ProyeccionMatriz.mes.in_(meses_importados),
            ProyeccionMatriz.tipo_plp.isnot(None),
            ProyeccionMatriz.tipo_plp != '',
        ).all()
        for proyeccion in existentes_mes:
            clave = (proyeccion.tipo_plp, proyeccion.mes, normalizar_header(proyeccion.campania))
            if clave not in claves_entradas:
                antes.append(snapshot_proyeccion(proyeccion))
                eliminadas.append(proyeccion.id)
                db.session.delete(proyeccion)
        if eliminadas:
            db.session.flush()
    for tipo, mes, campania, horas, carga_semanal, carga_horaria, cumplimiento in entradas:
        proyeccion = buscar_proyeccion_plp(tipo, campania, mes)
        antes.append(snapshot_proyeccion(proyeccion))
        if proyeccion:
            actualizadas += 1
        else:
            proyeccion = ProyeccionMatriz()
            db.session.add(proyeccion)
            creadas += 1
        aplicar_calculo_proyeccion(proyeccion, {
            'cliente': 'Personal',
            'campania': campania,
            'tipo_plp': tipo,
            'horas_carga_manual': True,
            'horas_requeridas_manual': horas,
            'carga_semanal_plp': carga_semanal,
            'carga_horaria_plp': carga_horaria,
            'porcentaje_cumplimiento': cumplimiento,
            'jornadas': [],
        }, mes, feriados)
        guardadas.append(proyeccion)
    db.session.flush()
    registrar_historial(
        'importacion', 'proyeccion_matriz', str(year),
        f'Importación anual PLP {year}: {len(guardadas)} registro(s)',
        antes={'proyecciones': antes},
        despues={'proyecciones': [snapshot_proyeccion(item) for item in guardadas], 'ids_eliminados': eliminadas},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'PLP {year} actualizado: {actualizadas} reemplazadas, {creadas} nuevas y {len(eliminadas)} anteriores eliminadas',
        'actualizadas': actualizadas,
        'creadas': creadas,
        'eliminadas': len(eliminadas),
        'origen': 'libro_operativo' if libro_operativo else 'plantilla_plp',
    })


@main_bp.route('/api/matriz-proyecciones/revision', methods=['POST'])
@edicion_requerida
def api_revisar_matriz_proyeccion():
    """Describe el impacto usando el cálculo vigente sobre objetos sin persistir."""
    data = request.get_json(silent=True) or {}
    if data.get('modo') == 'plp':
        try:
            year = int(data.get('year'))
        except (TypeError, ValueError):
            year = 0
        if not 2020 <= year <= 2100:
            return jsonify({'success': False, 'errores': ['El año debe estar entre 2020 y 2100']}), 400
        registros = ProyeccionMatriz.query.filter_by(year=year).filter(
            ProyeccionMatriz.tipo_plp.isnot(None), ProyeccionMatriz.tipo_plp != ''
        ).all()
        entradas = data.get('filas') or []
        if not isinstance(entradas, list) or len(entradas) > 500 or any(not isinstance(item, dict) for item in entradas):
            return jsonify({'success': False, 'errores': ['La revisión admite hasta 500 filas PLP']}), 400
        coincidencias = []
        for entrada in entradas:
            actual = buscar_proyeccion_plp(entrada.get('tipo_plp'), entrada.get('campania'), entrada.get('mes'))
            coincidencias.append(actual.id if actual else None)
        return jsonify({'success': True, 'proyecciones': [item.to_dict() for item in registros], 'coincidencias': coincidencias})
    normalizado = payload_proyeccion(data)
    if normalizado['errores']:
        return jsonify({'success': False, 'errores': normalizado['errores']}), 400
    valores = normalizado['valores']
    if data.get('id'):
        actual = ProyeccionMatriz.query.get_or_404(data['id'])
        if (actual.cliente, actual.campania, actual.mes) != (
            valores['cliente'], valores['campania'], valores['mes']
        ):
            return jsonify({'success': False, 'errores': [
                'Para cambiar cliente, campaña o mes, iniciá una proyección nueva.'
            ]}), 400
    meses_revision = [valores['mes']] if valores.get('horas_carga_manual') else meses_proyeccion_desde(valores['mes'])
    feriados = fechas_feriadas_activas(valores['year'])
    filas = []
    for mes in meses_revision:
        actual = (buscar_proyeccion_plp(valores['tipo_plp'], valores['campania'], mes)
                  if valores.get('tipo_plp') else ProyeccionMatriz.query.filter_by(
                      cliente=valores['cliente'], campania=valores['campania'], mes=mes
                  ).first())
        # This transient object and its jornadas are never added to the session.
        propuesta = aplicar_calculo_proyeccion(ProyeccionMatriz(), valores, mes, feriados)
        filas.append({
            'mes': mes, 'mes_label': etiqueta_mes_proyeccion(mes),
            'accion': 'Actualizar' if actual else 'Crear',
            'horas_actuales': round(actual.horas_proyectadas, 2) if actual else None,
            'horas_propuestas': round(propuesta.horas_proyectadas, 2),
            'dias_objetivo': propuesta.dias_objetivo,
        })
    return jsonify({
        'success': True, 'cliente': valores['cliente'], 'campania': valores['campania'],
        'tipo_plp': valores.get('tipo_plp'), 'filas': filas,
    })


@main_bp.route('/api/matriz-proyecciones', methods=['POST'])
@edicion_requerida
def api_guardar_matriz_proyeccion():
    data = request.get_json(silent=True) or {}
    normalizado = payload_proyeccion(data)
    if normalizado['errores']:
        return jsonify({'success': False, 'errores': normalizado['errores']}), 400
    valores = normalizado['valores']
    proyeccion_id = data.get('id')
    if proyeccion_id:
        proyeccion = ProyeccionMatriz.query.get_or_404(proyeccion_id)
        if (
            proyeccion.cliente != valores['cliente']
            or proyeccion.campania != valores['campania']
            or proyeccion.mes != valores['mes']
        ):
            return jsonify({'success': False, 'errores': ['La edición replica ajustes sobre la misma campaña y mes. Para cambiar cliente, campaña o mes, cree una proyección nueva.']}), 400

    proyecciones_guardadas = []
    feriados = fechas_feriadas_activas(valores['year'])
    antes_snapshots = []

    meses_a_guardar = [valores['mes']] if valores.get('horas_carga_manual') else meses_proyeccion_desde(valores['mes'])
    for mes in meses_a_guardar:
        if valores.get('tipo_plp'):
            proyeccion = buscar_proyeccion_plp(valores['tipo_plp'], valores['campania'], mes)
        else:
            proyeccion = ProyeccionMatriz.query.filter_by(
                cliente=valores['cliente'],
                campania=valores['campania'],
                mes=mes,
            ).first()
        antes_snapshots.append(snapshot_proyeccion(proyeccion))
        if not proyeccion:
            proyeccion = ProyeccionMatriz()
            db.session.add(proyeccion)

        aplicar_calculo_proyeccion(proyeccion, valores, mes, feriados)
        proyecciones_guardadas.append(proyeccion)

    db.session.flush()
    despues_snapshots = [snapshot_proyeccion(proyeccion) for proyeccion in proyecciones_guardadas]
    registrar_historial(
        'edicion' if any(antes_snapshots) else 'creacion',
        'proyeccion_matriz',
        valores['mes'],
        f'Proyecciones guardadas: {valores["cliente"]} / {valores["campania"]} desde {valores["mes"]}',
        antes={'proyecciones': antes_snapshots},
        despues={'proyecciones': despues_snapshots},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'{len(proyecciones_guardadas)} proyeccion(es) guardada(s)',
        'proyecciones': [
            {**proyeccion.to_dict(), 'mes_label': etiqueta_mes_proyeccion(proyeccion.mes)}
            for proyeccion in proyecciones_guardadas
        ],
    })


@main_bp.route('/api/matriz-proyecciones/<int:proyeccion_id>', methods=['DELETE'])
@eliminacion_requerida
def api_eliminar_matriz_proyeccion(proyeccion_id):
    proyeccion = ProyeccionMatriz.query.get_or_404(proyeccion_id)
    antes = snapshot_proyeccion(proyeccion)
    db.session.delete(proyeccion)
    registrar_historial(
        'eliminacion',
        'proyeccion_matriz',
        proyeccion_id,
        f'Proyeccion eliminada: {antes.get("cliente")} / {antes.get("campania")} / {antes.get("mes")}',
        antes={'proyecciones': [antes]},
        despues={'proyecciones': []},
    )
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Proyección eliminada'})


@main_bp.route('/api/matriz-proyecciones/eliminar-todo', methods=['POST'])
@eliminacion_requerida
def api_eliminar_todas_matriz_proyecciones():
    data = request.get_json(silent=True) or {}
    try:
        year = int(data.get('year') or anio_operativo())
    except (TypeError, ValueError):
        return jsonify({'success': False, 'errores': ['El año no es valido']}), 400

    meses = [item['value'] for item in opciones_meses_proyeccion(year)]
    proyecciones = ProyeccionMatriz.query.filter(ProyeccionMatriz.mes.in_(meses)).order_by(
        ProyeccionMatriz.cliente,
        ProyeccionMatriz.campania,
        ProyeccionMatriz.mes,
    ).all()
    if not proyecciones:
        return jsonify({'success': False, 'errores': [f'No hay proyecciones cargadas para {year}']}), 404

    antes = [snapshot_proyeccion(proyeccion) for proyeccion in proyecciones]
    for proyeccion in proyecciones:
        db.session.delete(proyeccion)
    registrar_historial(
        'eliminacion',
        'proyeccion_matriz',
        year,
        f'Eliminacion total de proyecciones {year}: {len(proyecciones)} registro(s)',
        antes={'proyecciones': antes},
        despues={'proyecciones': []},
    )
    db.session.flush()
    pendientes = [snapshot for snapshot in antes if existe_proyeccion_snapshot(snapshot)]
    if pendientes:
        db.session.rollback()
        return jsonify({'success': False, 'errores': ['No se pudieron eliminar todas las proyecciones']}), 500
    db.session.commit()
    return jsonify({'success': True, 'mensaje': f'{len(proyecciones)} proyeccion(es) eliminada(s)'})


@main_bp.route('/api/matriz-proyecciones/deshacer-ultimo', methods=['POST'])
@edicion_requerida
def api_deshacer_ultima_proyeccion():
    usuario = usuario_actual()
    query = HistorialCambio.query.filter(
        HistorialCambio.entidad == 'proyeccion_matriz',
        HistorialCambio.accion != 'deshacer',
    )
    if usuario and not usuario.es_administrador:
        query = query.filter(HistorialCambio.usuario_id == usuario.id)
    item = None
    for candidato in query.order_by(HistorialCambio.creado_en.desc(), HistorialCambio.id.desc()).limit(50).all():
        if not historial_movimiento_deshace(candidato.id):
            item = candidato
            break
    if not item:
        return jsonify({'success': False, 'errores': ['No hay movimientos de proyecciones para deshacer']}), 404
    resultado, status = deshacer_item_historial(item)
    return jsonify(resultado), status


@main_bp.route('/api/matriz-proyecciones/template', methods=['GET'])
@login_requerido
def api_template_matriz_proyecciones():
    year = int(request.args.get('year') or anio_operativo())
    meses = [item['value'] for item in opciones_meses_proyeccion(year)]
    registros = ProyeccionMatriz.query.filter(ProyeccionMatriz.mes.in_(meses)).order_by(
        ProyeccionMatriz.cliente,
        ProyeccionMatriz.campania,
        ProyeccionMatriz.mes,
    ).all()

    headers = [
        'Cliente', 'Campaña', 'Año', 'Mes',
        'Dotación requerida', 'Carga semanal', 'Hs diarias', 'Q dias objetivo',
        'Hs requeridas jornada', 'Dotacion total', 'Hs requeridas total',
        '% cumplimiento', 'Horas proyectadas total',
    ]
    rows = [[
        'Ej: BNA',
        'Ej: BNA Mora',
        year,
        f'{year}-01',
        'Ej: 9',
        'Ej: L a V',
        'Ej: 6',
        'Calculado por sistema',
        'Calculado por sistema',
        'Calculado por sistema',
        'Calculado por sistema',
        'Ej: 100',
        'Calculado por sistema',
    ]]
    for registro in registros:
        jornadas = registro.jornadas or [ProyeccionMatrizJornada(
            dotacion_requerida=registro.dotacion_requerida,
            carga_semanal=registro.carga_semanal,
            carga_horaria=registro.carga_horaria,
            dias_objetivo=registro.dias_objetivo,
            horas_requeridas=registro.horas_requeridas,
        )]
        for jornada in jornadas:
            rows.append([
                registro.cliente,
                registro.campania,
                registro.year,
                registro.mes,
                jornada.dotacion_requerida or 0,
                jornada.carga_semanal or 'L a V',
                jornada.carga_horaria or 0,
                jornada.dias_objetivo or 0,
                round(jornada.horas_requeridas or 0, 2),
                registro.dotacion_requerida or 0,
                round(registro.horas_requeridas or 0, 2),
                registro.porcentaje_cumplimiento or 0,
                round(registro.horas_proyectadas or 0, 2),
            ])

    contenido = crear_xlsx(headers, rows)
    return Response(
        contenido,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename="plantilla_proyecciones_{year}.xlsx"'}
    )


@main_bp.route('/api/matriz-proyecciones/importar', methods=['POST'])
@carga_requerida
def api_importar_matriz_proyecciones():
    archivo = request.files.get('archivo')
    if not archivo or not archivo.filename:
        return jsonify({'success': False, 'errores': ['Seleccione un archivo para importar']}), 400

    nombre = archivo.filename.lower()
    contenido_bytes = archivo.read()
    try:
        if nombre.endswith('.xlsx'):
            filas = filas_desde_xlsx(contenido_bytes)
        elif nombre.endswith('.csv'):
            filas = filas_desde_csv(decodificar_texto_importacion(contenido_bytes))
        else:
            return jsonify({'success': False, 'errores': ['Use un archivo .xlsx o .csv generado desde el template']}), 400
    except Exception:
        return jsonify({'success': False, 'errores': ['No pude leer el archivo. Descargue nuevamente el template y vuelva a completarlo.']}), 400

    if len(filas) < 2:
        return jsonify({'success': False, 'errores': ['No se encontraron filas para importar']}), 400

    headers = [normalizar_header(celda) for celda in filas[0]]
    mapa = {header: index for index, header in enumerate(headers)}
    requeridas = {
        'cliente': 'cliente',
        'campana': 'campania',
        'campaña': 'campania',
        'ano': 'year',
        'año': 'year',
        'mes': 'mes',
        'personas': 'dotacion_requerida',
        'dotacion requerida': 'dotacion_requerida',
        'carga semanal': 'carga_semanal',
        'hs diarias': 'carga_horaria',
        '% cumplimiento': 'porcentaje_cumplimiento',
        'cumplimiento': 'porcentaje_cumplimiento',
        'porcentaje cumplimiento': 'porcentaje_cumplimiento',
        'hs requeridas total': 'horas_requeridas_total',
        'horas requeridas total': 'horas_requeridas_total',
        'horas proyectadas total': 'horas_proyectadas_total',
        'horas proyectadas': 'horas_proyectadas_total',
    }
    columnas = {}
    for header, destino in requeridas.items():
        if header in mapa:
            columnas[destino] = mapa[header]
    faltantes = [campo for campo in ('cliente', 'campania', 'year', 'mes', 'dotacion_requerida', 'carga_semanal', 'carga_horaria') if campo not in columnas]
    if faltantes:
        return jsonify({'success': False, 'errores': [f'Faltan columnas requeridas: {", ".join(faltantes)}']}), 400

    grupos = {}
    errores = []
    for indice, fila in enumerate(filas[1:], start=2):
        if not any(str(celda or '').strip() for celda in fila):
            continue

        def celda(campo):
            posicion = columnas.get(campo)
            return fila[posicion] if posicion is not None and posicion < len(fila) else ''

        cliente = str(celda('cliente') or '').strip()
        if normalizar_header(cliente).startswith('ej:'):
            continue
        campania = str(celda('campania') or '').strip()
        mes = mes_valido(celda('mes'))
        try:
            year = int(float(str(celda('year')).strip()))
            dotacion = parse_numero(celda('dotacion_requerida'))
            carga_horaria = parse_numero(celda('carga_horaria'))
            porcentaje = parse_numero(celda('porcentaje_cumplimiento')) if 'porcentaje_cumplimiento' in columnas and str(celda('porcentaje_cumplimiento')).strip() else 100
            # Excel entrega una celda porcentual como decimal: 98% llega como 0.98.
            # Si el archivo ya trae 98 o "98%", parse_numero devuelve 98 y se conserva.
            if 0 < abs(porcentaje) <= 1:
                porcentaje *= 100
            horas_requeridas_total = parse_numero(celda('horas_requeridas_total')) if 'horas_requeridas_total' in columnas and str(celda('horas_requeridas_total')).strip() else None
            horas_proyectadas_total = parse_numero(celda('horas_proyectadas_total')) if 'horas_proyectadas_total' in columnas and str(celda('horas_proyectadas_total')).strip() else None
        except ValueError:
            errores.append(f'Fila {indice}: hay valores numericos invalidos')
            continue
        if not cliente or not campania or not mes:
            errores.append(f'Fila {indice}: cliente, campaña y mes son obligatorios')
            continue
        carga_semanal = normalizar_carga_semanal(celda('carga_semanal'))
        cumplimiento_explicito = (
            'porcentaje_cumplimiento' in columnas
            and str(celda('porcentaje_cumplimiento')).strip() != ''
        )
        clave = (cliente, campania, mes)
        grupos.setdefault(clave, {
            'cliente': cliente,
            'campania': campania,
            'year': year,
            'mes': mes,
            'porcentaje_cumplimiento': porcentaje,
            'cumplimiento_explicito': cumplimiento_explicito,
            'horas_requeridas_total': horas_requeridas_total,
            'horas_proyectadas_total': horas_proyectadas_total,
            'jornadas': [],
        })
        if horas_requeridas_total is not None:
            grupos[clave]['horas_requeridas_total'] = horas_requeridas_total
        if horas_proyectadas_total is not None:
            grupos[clave]['horas_proyectadas_total'] = horas_proyectadas_total
        if cumplimiento_explicito:
            grupos[clave]['porcentaje_cumplimiento'] = porcentaje
            grupos[clave]['cumplimiento_explicito'] = True
        grupos[clave]['jornadas'].append({
            'dotacion_requerida': dotacion,
            'carga_semanal': carga_semanal,
            'carga_horaria': carga_horaria,
        })

    if errores:
        return jsonify({'success': False, 'errores': errores[:20]}), 400
    if not grupos:
        return jsonify({'success': False, 'errores': ['No hay filas validas para importar']}), 400

    guardadas = []
    antes_snapshots = []
    years = set()
    for valores in grupos.values():
        normalizado = payload_proyeccion(valores)
        if normalizado['errores']:
            errores.extend(normalizado['errores'])
            continue
        datos = normalizado['valores']
        feriados = fechas_feriadas_activas(datos['year'])
        proyeccion = ProyeccionMatriz.query.filter_by(
            cliente=datos['cliente'],
            campania=datos['campania'],
            mes=datos['mes'],
        ).first()
        antes_snapshots.append(snapshot_proyeccion(proyeccion))
        if not proyeccion:
            proyeccion = ProyeccionMatriz()
            db.session.add(proyeccion)
        aplicar_calculo_proyeccion(proyeccion, datos, datos['mes'], feriados)
        horas_requeridas_total = valores.get('horas_requeridas_total')
        horas_proyectadas_total = valores.get('horas_proyectadas_total')
        if horas_requeridas_total is not None and horas_requeridas_total >= 0:
            proyeccion.horas_requeridas = horas_requeridas_total
            if (
                horas_proyectadas_total is not None
                and horas_requeridas_total > 0
                and not valores.get('cumplimiento_explicito')
            ):
                proyeccion.porcentaje_cumplimiento = (horas_proyectadas_total / horas_requeridas_total) * 100
        elif horas_proyectadas_total is not None and horas_proyectadas_total >= 0:
            proyeccion.horas_requeridas = horas_proyectadas_total
            proyeccion.porcentaje_cumplimiento = 100
        guardadas.append(proyeccion)
        years.add(datos['year'])

    if errores:
        return jsonify({'success': False, 'errores': errores[:20]}), 400
    db.session.flush()
    despues_snapshots = [snapshot_proyeccion(proyeccion) for proyeccion in guardadas]
    registrar_historial(
        'edicion' if any(antes_snapshots) else 'creacion',
        'proyeccion_matriz',
        ','.join(str(year) for year in sorted(years)),
        f'Importacion de proyecciones: {len(guardadas)} registro(s)',
        antes={'proyecciones': antes_snapshots},
        despues={'proyecciones': despues_snapshots},
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': f'{len(guardadas)} proyeccion(es) importada(s)',
        'years': sorted(years),
    })


@main_bp.route('/api/alertas', methods=['GET'])
@login_requerido
def api_alertas():
    """Alertas automaticas segun los datos filtrados."""
    registros = registros_filtrados()
    alertas = []

    if not registros:
        asignaciones = asignaciones_maestras_filtradas(filtros_request())
        if asignaciones:
            nombres = ', '.join(sorted({a.cliente for a in asignaciones})[:5])
            alertas.append({
                'tipo': 'info',
                'titulo': 'Asignación activa sin facturación',
                'detalle': f'{nombres}: existe en Datos Maestros pero todavía no tiene facturación para el período seleccionado.'
            })
            return jsonify({'success': True, 'alertas': alertas})
        alertas.append({
            'tipo': 'info',
            'titulo': 'Sin datos para el filtro',
            'detalle': 'No hay registros que coincidan con la seleccion actual.'
        })
        return jsonify({'success': True, 'alertas': alertas})

    resumen = resumen_registros(registros)
    if resumen['porcentaje_cumplimiento'] < 95:
        alertas.append({
            'tipo': 'danger',
            'titulo': 'Cumplimiento bajo',
            'cumplimiento': resumen['porcentaje_cumplimiento'],
            'detalle': f"El cumplimiento general es {resumen['porcentaje_cumplimiento']}%."
        })
    elif resumen['porcentaje_cumplimiento'] < 100:
        alertas.append({
            'tipo': 'warning',
            'titulo': 'Cumplimiento debajo del objetivo',
            'cumplimiento': resumen['porcentaje_cumplimiento'],
            'detalle': f"El cumplimiento general esta en {resumen['porcentaje_cumplimiento']}%."
        })

    desvio_dashboard = resumen_dashboard(registros)['desvio']
    if desvio_dashboard < 0:
        alertas.append({
            'tipo': 'danger',
            'titulo': 'Desvio negativo',
            'importe': desvio_dashboard,
            'detalle': f"El desvio acumulado es {desvio_dashboard}."
        })

    exceso_horas = [r for r in registros if r.horas_facturadas > r.horas_objetivo]
    if exceso_horas:
        alertas.append({
            'tipo': 'warning',
            'titulo': 'Horas facturadas sobre objetivo',
            'detalle': f"{len(exceso_horas)} registro(s) superan las horas objetivo."
        })

    grupos = {}
    for registro in registros:
        grupos.setdefault(registro.cliente, []).append(registro)
    if any(abs(resumen_dashboard(items)['desvio']) >= 0.005 for items in grupos.values()):
        alertas.append({
            'tipo': 'danger',
            'titulo': 'Alertas',
            'apertura': 'desvio',
            'detalle': 'Ranking de clientes por desvío acumulado. Primero las mayores pérdidas; al final, las compensaciones positivas.'
        })

    if not alertas:
        alertas.append({
            'tipo': 'success',
            'titulo': 'Operacion dentro de objetivo',
            'detalle': 'No se detectaron desvios criticos en la seleccion actual.'
        })

    return jsonify({'success': True, 'alertas': alertas})


@main_bp.route('/api/alertas/apertura', methods=['GET'])
@login_requerido
def api_apertura_alerta():
    from .alertas_dashboard import TIPOS_APERTURA, apertura_alerta
    tipo = request.args.get('alerta','')
    if tipo not in TIPOS_APERTURA:
        return jsonify(success=False, errores=['La alerta no es válida.']), 400
    registros = registros_filtrados()
    asignaciones = asignaciones_maestras_filtradas(filtros_request()) if tipo == 'sin_facturacion' and not registros else ()
    return jsonify(apertura_alerta(registros,tipo,asignaciones))


@main_bp.route('/api/exportar_excel', methods=['GET'])
@login_requerido
def api_exportar_excel():
    """Exporta los registros filtrados en un archivo compatible con Excel."""
    registros = aplicar_filtros(Facturacion2026.query, **filtros_request()).order_by(
        Facturacion2026.fecha.desc()
    ).all()

    headers = [
        'Fecha', 'Mes', 'Cliente', 'Gerente', 'Jefe de Site', 'Campaña', 'Sub campaña', 'Tipo de negocio', 'Tipo de VH', 'Horas objetivo',
        'Horas facturadas', 'Horas Penalizacion ADH', 'Valor hora objetivo', 'Valor hora alcanzado', 'Facturado en horas manual', 'Tarificacion', 'Importe fijo facturado', 'Variable Objetivo', 'Variable Productivo',
        '% cumplimiento horas',
        'Objetivo facturacion horas', 'Objetivo facturacion bono', 'Facturacion objetivo',
        'Facturado horas', 'Facturado bono', 'Variable Productivo', 'Penalizaciones por incumplimientos',
        'Next Gen', 'Otros', 'Total facturado', 'Desvio', '% cumplimiento'
    ]
    rows = []
    for r in registros:
        rows.append([
            r.fecha.isoformat(), r.mes, r.cliente, r.gerente or '', r.jefe_site or '',
            r.campania or '', r.subcampania or '', r.tipo_negocio or '', r.tipo_jornada,
            r.horas_objetivo, r.horas_facturadas, r.horas_penalizadas or 0,
            r.valor_hora_objetivo if r.valor_hora_objetivo else r.valor_hora,
            r.valor_hora_alcanzado,
            r.facturado_horas_manual if r.facturado_horas_manual is not None else '',
            r.tarifacion or 0,
            r.importe_fijo if r.importe_fijo is not None else '',
            r.variable_objetivo or 0,
            r.variable_productivo or 0,
            round(r.porcentaje_cumplimiento_horas, 2),
            round(r.objetivo_facturacion_horas, 2), round(r.objetivo_facturacion_bono, 2),
            round(r.facturacion_objetivo, 2), round(r.facturado_horas, 2),
            round(r.facturado_bono, 2), round(r.variable_productivo_calculo, 2), round(r.penalizaciones_incumplimientos, 2),
            r.netx_gen or 0, r.otros or 0,
            round(r.total_dashboard, 2),
            round(r.total_dashboard - r.total_teorico, 2),
            round((r.total_dashboard / r.total_teorico * 100) if r.total_teorico > 0 else 0, 2)
        ])

    table_rows = ['<tr>' + ''.join(f'<th>{escape(h)}</th>' for h in headers) + '</tr>']
    for row in rows:
        table_rows.append('<tr>' + ''.join(f'<td>{escape(str(value))}</td>' for value in row) + '</tr>')

    html = (
        '<html><head><meta charset="utf-8"></head><body>'
        '<table border="1">'
        + ''.join(table_rows) +
        '</table></body></html>'
    )
    filename = f"facturacion_{datetime.now().strftime('%Y%m%d_%H%M')}.xls"
    return Response(
        html,
        content_type='application/vnd.ms-excel; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'}
    )


@main_bp.route('/api/template_carga', methods=['GET'])
@carga_requerida
def api_template_carga():
    """Descarga una plantilla xlsx para carga masiva."""
    headers = [label for _, label in COLUMNAS_IMPORTACION]
    ayuda_por_campo = {
        'cliente': 'Debe existir en Datos Maestros',
        'subcampania': 'Debe hacer match único con Cuenta',
        'tipo_jornada': 'Diurna, Nocturna, Feriado, Capacitación, Diurnas Feriado, Nocturnas Feriado, horas líder o radio',
        'mes': 'YYYY-MM, MM/YYYY o fecha Excel',
        'horas_objetivo': 'Número',
        'horas_facturadas': 'Número',
        'valor_hora': 'Número',
        'facturado_horas_manual': 'Opcional; si está vacío se calcula Horas × Valor Hora',
        'unidad': 'Base para calcular Variable productivo',
        'porcentaje_variable': 'Porcentaje; se guarda para la campaña y el mes',
        'variable_productivo': 'Opcional; si está vacío se calcula Unidad × % Variable',
        'ajuste_bono_penalizacion': 'Positivo = bono; negativo = penalización',
        'total_facturado_informado': 'Control: debe coincidir con el total calculado',
    }
    ayuda = [ayuda_por_campo.get(campo, 'Opcional') for campo, _ in COLUMNAS_IMPORTACION]
    contenido = crear_xlsx(headers, [ayuda])
    return Response(
        contenido,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={
            'Content-Disposition': 'attachment; filename="plantilla_carga_facturacion_tipo_negocio.xlsx"',
            'Cache-Control': 'no-store, no-cache, must-revalidate, max-age=0',
            'Pragma': 'no-cache',
        }
    )


@main_bp.route('/api/importar_datos', methods=['POST'])
@carga_requerida
def api_importar_datos():
    """Importa registros desde la plantilla Excel/CSV."""
    archivo = request.files.get('archivo')
    if not archivo:
        return jsonify({'success': False, 'errores': ['Debe adjuntar un archivo']}), 400

    try:
        contenido_bytes = archivo.read()
        nombre = (archivo.filename or '').lower()
        if nombre.endswith('.xlsx'):
            filas = filas_desde_xlsx(contenido_bytes)
        else:
            try:
                contenido = contenido_bytes.decode('utf-8-sig')
            except UnicodeDecodeError:
                contenido = contenido_bytes.decode('cp1252')
            if nombre.endswith('.xls') and '<table' not in contenido.lower():
                return jsonify({
                    'success': False,
                    'errores': ['Ese archivo .xls no es la plantilla esperada. Descargue nuevamente el template .xlsx, complete las filas y vuelva a subirlo.']
                }), 400
            filas = filas_desde_html(contenido) if nombre.endswith('.xls') or '<table' in contenido.lower() else filas_desde_csv(contenido)

        datos = datos_desde_filas(filas)
        if not datos:
            return jsonify({'success': False, 'errores': ['No se encontraron filas para importar. Revise que el archivo tenga encabezados y datos.']}), 400

        confirmar_reemplazo = request.form.get('confirmar_reemplazo') == '1'
        try:
            resoluciones = json.loads(request.form.get('resoluciones') or '{}')
        except json.JSONDecodeError:
            resoluciones = {}
        creados = 0
        reemplazados = 0
        errores = []
        items_validos = []
        conflictos_por_clave = {}
        porcentajes_por_clave = {}
        resoluciones_pendientes = []
        for indice, item in enumerate(datos, start=2):
            if indice == 2 and (
                str(item.get('fecha', '')).startswith('YYYY')
                or str(item.get('cliente', '')).startswith('Debe existir en Datos Maestros')
            ):
                continue

            # Las planillas operativas pueden traer meses futuros ya armados con
            # nombres y tipos, pero sin datos. No deben convertirse en registros
            # de facturación en cero.
            campos_numericos_importacion = (
                'horas_objetivo', 'horas_facturadas', 'valor_hora',
                'facturado_horas_manual', 'tarifacion', 'unidad',
                'porcentaje_variable', 'variable_productivo',
                'ajuste_bono_penalizacion', 'netx_gen', 'otros',
                'total_facturado_informado',
            )
            if all(item.get(campo) in (None, '') for campo in campos_numericos_importacion):
                continue

            try:
                preparar_fila_migracion_facturacion(item)
            except (TypeError, ValueError) as exc:
                errores.append(f'Fila {indice}: valores inválidos: {exc}')
                continue

            item.setdefault('bonos', 0)
            item.setdefault('horas_penalizadas', 0)
            item['penalizaciones'] = normalizar_importe_ajuste('penalizaciones', item.get('penalizaciones'))
            item.setdefault('netx_gen', 0)
            item.setdefault('otros', 0)
            item.setdefault('tarifacion', None)
            item.setdefault('importe_fijo', None)
            item.setdefault('variable_objetivo', 0)
            item.setdefault('variable_productivo', 0)
            item.setdefault('valor_hora_objetivo', item.get('valor_hora'))

            cuenta_original = str(item.get('cliente') or '').strip()
            subcampania_original = str(item.get('subcampania') or '').strip()
            resolucion = resoluciones.get(str(indice)) or {}
            if item.get('_importacion_directa_personal'):
                _, error_asignacion = resolver_personal_importacion_directa(item)
            elif resolucion.get('accion') == 'vincular':
                asignacion_resuelta = db.session.get(AsignacionComercial, int(resolucion.get('asignacion_id') or 0))
                if not asignacion_resuelta or not asignacion_resuelta.activa:
                    errores.append(f'Fila {indice}: la asociación elegida ya no está disponible')
                    continue
                aplicar_asignacion_a_fila(item, asignacion_resuelta)
                error_asignacion = None
            elif resolucion.get('accion') == 'crear':
                gerente = str(resolucion.get('gerente') or '').strip()
                jefe_site = str(resolucion.get('jefe_site') or '').strip()
                if not gerente or not jefe_site:
                    errores.append(f'Fila {indice}: para crear el maestro debe indicar gerente y jefe de site')
                    continue
                cliente_nuevo = str(resolucion.get('cliente') or cuenta_original).strip()
                campania_nueva = str(resolucion.get('campania') or cuenta_original).strip()
                campos_nuevos = {
                    'cliente': cliente_nuevo,
                    'gerente': gerente,
                    'jefe_site': jefe_site,
                    'campania': campania_nueva,
                    'subcampania': subcampania_original,
                    'tipo_negocio': str(resolucion.get('tipo_negocio') or '').strip() or None,
                    'es_next_gen': bool(item.get('_es_next_gen_sin_horas')),
                }
                asignacion_resuelta, _ = obtener_o_crear_asignacion(campos_nuevos)
                aplicar_asignacion_a_fila(item, asignacion_resuelta)
                error_asignacion = None
            else:
                _, error_asignacion = resolver_asignacion_importacion(item)
            if error_asignacion:
                resoluciones_pendientes.append({
                    'fila': indice,
                    'cuenta': cuenta_original,
                    'subcampania': subcampania_original,
                    'mensaje': error_asignacion,
                    'opciones': opciones_maestro_para_fila(item),
                })
                continue

            if item.get('_es_next_gen_sin_horas'):
                item['es_next_gen'] = True
                item['tipo_jornada'] = 'NextGen'

            error_total = validar_total_fila_migracion(item)
            if error_total:
                errores.append(f'Fila {indice}: {error_total}')
                continue
            error_variable = validar_variable_fila_migracion(item)
            if error_variable:
                errores.append(f'Fila {indice}: {error_variable}')
                continue
            if item.get('porcentaje_variable') not in (None, ''):
                clave_porcentaje = (item['cliente'], item['campania'], item['mes'])
                porcentaje = parse_numero(item.get('porcentaje_variable'))
                anterior = porcentajes_por_clave.get(clave_porcentaje)
                if anterior is not None and abs(anterior - porcentaje) > 0.0001:
                    errores.append(
                        f'Fila {indice}: el % Variable {porcentaje} contradice otro valor {anterior} '
                        f'para {item["cliente"]} / {item["campania"]} / {item["mes"]}'
                    )
                    continue
                porcentajes_por_clave[clave_porcentaje] = porcentaje

            errores_fila = validar_payload_facturacion(
                item,
                exigir_configuracion_valor_hora=False,
                preservar_valores_importados=True,
            )
            if errores_fila:
                errores.append(f'Fila {indice}: ' + '; '.join(errores_fila))
                continue
            try:
                existentes_exactos = query_reemplazo_importacion(item).all()
                if item.get('_importacion_directa_personal'):
                    existentes = query_reemplazo_personal_mes(item).all()
                    if existentes:
                        clave = clave_reemplazo_personal_mes(item)
                        conflictos_por_clave.setdefault(
                            clave,
                            detalle_conflicto_personal_mes(indice, item, existentes)
                        )
                else:
                    existentes = []
                    if existentes_exactos:
                        errores.append(
                            f'Fila {indice}: ya existe un registro igual para {item["cliente"]} / {item["mes"]}. '
                            'La sustitución automática está disponible únicamente para Personal.'
                        )
                        continue
                items_validos.append((indice, item, existentes))
            except Exception as exc:
                errores.append(f'Fila {indice}: {exc}')

        if resoluciones_pendientes:
            db.session.rollback()
            return jsonify({
                'success': False,
                'requiere_resolucion_maestros': True,
                'mensaje': 'Hay servicios que necesitan vincularse o darse de alta.',
                'pendientes': resoluciones_pendientes,
                'errores': errores[:50],
            }), 409

        if errores:
            db.session.rollback()
            return jsonify({'success': False, 'creados': 0, 'errores': errores[:50]}), 400

        if conflictos_por_clave and not confirmar_reemplazo:
            return jsonify({
                'success': False,
                'requiere_confirmacion': True,
                'mensaje': 'La importación reemplazará el mes completo de Personal. Confirme para continuar.',
                'conflictos': list(conflictos_por_clave.values()),
                'errores': ['Ya existen datos de Personal para uno o más meses incluidos en el archivo.']
            }), 409

        grupos_reemplazo = {}
        items_nuevos = []
        for indice, item, existentes in items_validos:
            if existentes and confirmar_reemplazo:
                clave = clave_reemplazo_personal_mes(item)
                grupo = grupos_reemplazo.setdefault(clave, {
                    'items': [], 'existentes': {registro.id: registro for registro in existentes},
                })
                grupo['items'].append((indice, item))
                grupo['existentes'].update({registro.id: registro for registro in existentes})
            else:
                items_nuevos.append((indice, item))

        # Personal M-2 es una foto completa por mes. El grupo se reemplaza de
        # forma atómica para quitar también servicios que ya no vienen en el
        # archivo nuevo. Ningún otro cliente entra en este circuito.
        for clave, grupo in grupos_reemplazo.items():
            existentes = list(grupo['existentes'].values())
            antes_grupo = [snapshot_modelo(registro) for registro in existentes]
            try:
                for registro in existentes:
                    db.session.delete(registro)
                db.session.flush()
                nuevos = []
                for indice, item in grupo['items']:
                    nuevo = crear_registro_facturacion(
                        item,
                        exigir_configuracion_valor_hora=False,
                        preservar_facturado_manual=True,
                    )
                    guardar_porcentaje_variable_importado(item)
                    nuevos.append(nuevo)
                db.session.flush()
                registrar_historial(
                    'edicion', 'facturacion', existentes[0].id,
                    f'Grupo de facturación reemplazado: {grupo["items"][0][1]["cliente"]} / {grupo["items"][0][1]["mes"]}',
                    antes={'filas': antes_grupo},
                    despues={'filas': [snapshot_modelo(registro) for registro in nuevos]},
                    detalle=f'{len(existentes)} fila(s) anteriores reemplazadas por {len(nuevos)} fila(s) importadas.',
                )
                reemplazados += len(nuevos)
            except Exception as exc:
                primera_fila = grupo['items'][0][0]
                errores.append(f'Fila {primera_fila}: {exc}')

        for indice, item in items_nuevos:
            try:
                crear_registro_facturacion(
                    item,
                    exigir_configuracion_valor_hora=False,
                    preservar_facturado_manual=True,
                )
                guardar_porcentaje_variable_importado(item)
                creados += 1
            except Exception as exc:
                errores.append(f'Fila {indice}: {exc}')

        if errores:
            db.session.rollback()
            return jsonify({'success': False, 'creados': 0, 'errores': errores[:50]}), 400

        if creados == 0 and reemplazados == 0:
            db.session.rollback()
            return jsonify({
                'success': False,
                'creados': 0,
                'errores': [
                    'No se importó ningún registro. La plantilla descargada viene vacía: complete los datos desde la primera fila debajo del encabezado y vuelva a subirla.'
                ]
            }), 400

        db.session.commit()
        partes_mensaje = []
        if creados:
            partes_mensaje.append(f'{creados} creado(s)')
        if reemplazados:
            partes_mensaje.append(f'{reemplazados} reemplazado(s)')
        return jsonify({
            'success': True,
            'creados': creados,
            'reemplazados': reemplazados,
            'mensaje': 'Importacion completada: ' + ', '.join(partes_mensaje)
        })
    except zipfile.BadZipFile:
        db.session.rollback()
        return jsonify({'success': False, 'errores': ['No pude leer el Excel. Descargue nuevamente el template .xlsx y vuelva a completarlo.']}), 400
    except Exception as exc:
        db.session.rollback()
        return jsonify({'success': False, 'errores': [str(exc)]}), 500


@main_bp.route('/api/excepciones-calculo', methods=['GET'])
@edicion_requerida
def api_excepciones_calculo():
    excepciones = ExcepcionCalculo.query.order_by(ExcepcionCalculo.cliente, ExcepcionCalculo.campania).all()
    return jsonify({'success': True, 'excepciones': [item.to_dict() for item in excepciones]})


@main_bp.route('/api/excepciones-calculo', methods=['POST'])
@edicion_requerida
def api_crear_excepcion_calculo():
    data = request.get_json() or {}
    cliente = str(data.get('cliente') or '').strip()
    campania = str(data.get('campania') or '').strip()
    tipo = str(data.get('tipo_calculo') or 'facturado_horas_manual').strip()
    try:
        ajuste_objetivo = parse_numero(data.get('ajuste_vh_objetivo_pct'))
        ajuste_alcanzado = parse_numero(data.get('ajuste_vh_alcanzado_pct'))
    except ValueError:
        return jsonify({'success': False, 'errores': ['Los porcentajes de ajuste no son válidos']}), 400
    if not cliente or not campania:
        return jsonify({'success': False, 'errores': ['Cliente y campaña son obligatorios']}), 400
    if tipo not in ('facturado_horas_manual', 'facturado_manual_ajustes_vh', 'separar_ajuste_vh'):
        return jsonify({'success': False, 'errores': ['El tipo de cálculo no es válido']}), 400
    excepcion = ExcepcionCalculo.query.filter(
        func.lower(ExcepcionCalculo.cliente) == cliente.lower(),
        func.lower(ExcepcionCalculo.campania) == campania.lower(),
    ).first()
    es_nueva = excepcion is None
    if excepcion:
        excepcion.tipo_calculo = tipo
        excepcion.ajuste_vh_objetivo_pct = ajuste_objetivo
        excepcion.ajuste_vh_alcanzado_pct = ajuste_alcanzado
        excepcion.activa = True
    else:
        excepcion = ExcepcionCalculo(cliente=cliente, campania=campania, tipo_calculo=tipo, ajuste_vh_objetivo_pct=ajuste_objetivo, ajuste_vh_alcanzado_pct=ajuste_alcanzado)
        db.session.add(excepcion)
    db.session.flush()
    registrar_historial(
        'creacion' if es_nueva else 'edicion',
        'excepcion_calculo',
        excepcion.id,
        f'Excepción de cálculo: {cliente} / {campania}',
        despues=excepcion.to_dict(),
    )
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Excepción guardada', 'excepcion': excepcion.to_dict()})


@main_bp.route('/api/excepciones-calculo/<int:excepcion_id>', methods=['DELETE'])
@eliminacion_requerida
def api_eliminar_excepcion_calculo(excepcion_id):
    excepcion = db.session.get(ExcepcionCalculo, excepcion_id)
    if not excepcion:
        return jsonify({'success': False, 'errores': ['La excepción no existe']}), 404
    antes = excepcion.to_dict()
    db.session.delete(excepcion)
    registrar_historial(
        'eliminacion', 'excepcion_calculo', excepcion_id,
        f'Excepción eliminada: {antes["cliente"]} / {antes["campania"]}', antes=antes,
    )
    db.session.commit()
    return jsonify({'success': True, 'mensaje': 'Excepción eliminada'})


@main_bp.route('/api/asignaciones', methods=['GET'])
@carga_requerida
def api_asignaciones():
    """Lista de asociaciones predefinidas para carga y filtros."""
    solo_activas = request.args.get('activas', '1') != '0'
    query = AsignacionComercial.query
    if solo_activas:
        query = query.filter_by(activa=True)
    asignaciones = query.order_by(
        AsignacionComercial.cliente,
        AsignacionComercial.campania,
        AsignacionComercial.subcampania
    ).all()
    return jsonify({
        'success': True,
        'asignaciones': [asignacion.to_dict() for asignacion in asignaciones]
    })


@main_bp.route('/api/campanias', methods=['GET'])
@edicion_requerida
def api_campanias():
    """Lista el catálogo canónico y su ID estable por cliente + campaña."""
    solo_activas = request.args.get('activas', '1') != '0'
    query = Campania.query
    if solo_activas:
        query = query.filter_by(activa=True)
    if request.args.get('con_asignacion') == '1':
        query = query.filter(db.session.query(AsignacionComercial.id).filter(
            AsignacionComercial.campania_id == Campania.id,
            AsignacionComercial.activa.is_(True),
        ).exists())
    campanias = query.order_by(Campania.cliente, Campania.nombre).all()
    return jsonify({
        'success': True,
        'campanias': [campania.to_dict() for campania in campanias],
    })


@main_bp.route('/api/campanias/<int:campania_id>/valor-hora', methods=['PATCH'])
@edicion_requerida
def api_configurar_valor_hora_campania(campania_id):
    campania = db.session.get(Campania, campania_id)
    if not campania:
        return jsonify({'success': False, 'errores': ['La campaña no existe']}), 404
    data = request.get_json() or {}
    valor_hora_variable = data.get('valor_hora_variable')
    if valor_hora_variable is not None and not isinstance(valor_hora_variable, bool):
        return jsonify({'success': False, 'errores': ['Debe indicar Sí, No o Sin configurar']}), 400
    antes = campania.to_dict()
    campania.valor_hora_variable = valor_hora_variable
    db.session.flush()
    despues = campania.to_dict()
    registrar_historial(
        'edicion', 'campania', campania.id,
        f'Configuración de valor hora: {campania.cliente} / {campania.nombre}',
        antes=antes, despues=despues,
        detalle=(
            'Variable' if campania.valor_hora_variable is True
            else 'Repite valor hora objetivo' if campania.valor_hora_variable is False
            else 'Sin configurar'
        ),
    )
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': 'Configuración de valor hora guardada',
        'campania': campania.to_dict(),
    })


@main_bp.route('/api/asignaciones/<int:asignacion_id>', methods=['GET'])
@edicion_requerida
def api_obtener_asignacion(asignacion_id):
    """Obtiene una asociacion puntual desde la base."""
    asignacion = AsignacionComercial.query.get_or_404(asignacion_id)
    return jsonify({'success': True, 'asignacion': asignacion.to_dict()})


@main_bp.route('/api/asignaciones', methods=['POST'])
@edicion_requerida
def api_crear_asignacion():
    """Alta de una asociacion cliente/gerente/campaña/sub campaña."""
    return crear_asignacion_desde_request()


@main_bp.route('/api/catalogos/asignaciones', methods=['POST'])
@edicion_requerida
def api_crear_asignacion_catalogos():
    """Alta de datos maestros desde la pantalla de catalogos."""
    return crear_asignacion_desde_request()


def crear_asignacion_desde_request():
    try:
        data = request.get_json(silent=True) or request.form.to_dict() or {}
        es_next_gen = str(data.get('es_next_gen') or '').lower() in ('1', 'true', 'on', 'si', 'sí')
        nombre_next_gen = str(data.get('nombre_next_gen') or data.get('cliente') or '').strip()
        campos = {
            'cliente': str(data.get('cliente') or '').strip(),
            'gerente': str(data.get('gerente') or '').strip(),
            'jefe_site': str(data.get('jefe_site') or '').strip(),
            'campania': str(data.get('campania') or '').strip(),
            'subcampania': str(data.get('subcampania') or '').strip(),
            'tipo_negocio': str(data.get('tipo_negocio') or '').strip() or None,
            'es_next_gen': es_next_gen,
        }
        if es_next_gen:
            campos.update(cliente=nombre_next_gen, gerente='NextGen', jefe_site='NextGen',
                          campania=nombre_next_gen, subcampania=nombre_next_gen, tipo_negocio='NextGen')
        else:
            normalizar_identidad_campania(campos)
        campos['cliente'], campos['campania'] = canonizar_cliente_campania(campos['cliente'], campos['campania'])
        _, campos['subcampania'] = canonizar_cliente_campania(campos['cliente'], campos['subcampania'])
        campos['gerente'] = normalizar_gerente(campos['gerente'])
        campos['jefe_site'] = normalizar_jefe_site(campos['jefe_site'])
        grupo_facturacion = str(data.get('grupo_facturacion') or '').strip() or inferir_grupo_facturacion(campos['cliente'], campos['campania'])
        segmento = str(data.get('segmento') or '').strip() or segmento_inferido_asignacion(
            campos['cliente'], campos['campania'], campos['subcampania'], campos['tipo_negocio'],
        )
        errores = [f'{campo} es obligatorio' for campo, valor in campos.items() if campo not in ('tipo_negocio', 'es_next_gen') and not valor]
        if errores:
            return jsonify({'success': False, 'errores': errores}), 400

        existente = AsignacionComercial.query.filter_by(**campos).first()
        if not existente:
            # Algunas asociaciones antiguas conservan otra grafía de gerente o jefe.
            candidatas = AsignacionComercial.query.filter_by(
                cliente=campos['cliente'], campania=campos['campania'],
                subcampania=campos['subcampania'], tipo_negocio=campos['tipo_negocio'],
                es_next_gen=campos['es_next_gen'],
            ).all()
            existente = next((item for item in candidatas
                              if normalizar_gerente(item.gerente) == campos['gerente']
                              and normalizar_jefe_site(item.jefe_site) == campos['jefe_site']), None)
        if existente:
            existente.activa = True
            if str(data.get('grupo_facturacion') or '').strip() or not existente.grupo_facturacion:
                existente.grupo_facturacion = grupo_facturacion
            if str(data.get('segmento') or '').strip() or not existente.segmento:
                existente.segmento = segmento
            if not existente.campania_id:
                existente.campania_catalogo = obtener_o_crear_campania(campos['cliente'], campos['campania'])
            db.session.commit()
            return jsonify({'success': True, 'mensaje': f'La asociación ya existía (ID {existente.id}) y quedó activa', 'asignacion': existente.to_dict()})

        campania = obtener_o_crear_campania(campos['cliente'], campos['campania'])
        asignacion = AsignacionComercial(
            **campos,
            campania_catalogo=campania,
            grupo_facturacion=grupo_facturacion,
            segmento=segmento,
        )
        db.session.add(asignacion)
        db.session.flush()
        try:
            registrar_historial(
                'creacion',
                'asignacion',
                asignacion.id,
                f'Asociacion creada: {asignacion.label}',
                despues=asignacion.to_dict(),
            )
        except Exception as historial_error:
            current_app.logger.exception('No se pudo registrar historial de asignacion: %s', historial_error)
        db.session.commit()
        return jsonify({'success': True, 'mensaje': 'Asociacion creada correctamente', 'asignacion': asignacion.to_dict()})
    except IntegrityError as exc:
        db.session.rollback()
        current_app.logger.exception('Conflicto de identidad comercial al crear asociación')
        es_duplicado = (
            'UNIQUE constraint failed' in str(exc.orig)
            or getattr(exc.orig, 'sqlstate', None) == '23505'
            or getattr(exc.orig, 'pgcode', None) == '23505'
        )
        if es_duplicado:
            return jsonify({'success': False, 'errores': ['La asociación o campaña ya existe con ese nombre. Actualizá la lista y editá la asociación existente.']}), 409
        return jsonify({'success': False, 'errores': ['No se pudo guardar la asociación por un dato incompatible. Revisá los campos e intentá nuevamente.']}), 400
    except Exception:
        db.session.rollback()
        current_app.logger.exception('Error creando asignacion')
        return jsonify({'success': False, 'errores': ['No se pudo guardar la asociación. Intentá nuevamente o contactá a soporte.']}), 500


@main_bp.route('/api/asignaciones/<int:asignacion_id>', methods=['PATCH', 'PUT'])
@edicion_requerida
def api_actualizar_asignacion(asignacion_id):
    data = request.get_json() or {}
    if not validar_confirmacion_accion(data):
        return jsonify({'success': False, 'errores': ['La confirmacion no es valida']}), 403

    asignacion = AsignacionComercial.query.get_or_404(asignacion_id)
    if data.get('es_next_gen'):
        nombre_next_gen = str(data.get('nombre_next_gen') or data.get('cliente') or asignacion.cliente).strip()
        data.update(cliente=nombre_next_gen, gerente='NextGen', jefe_site='NextGen',
                    campania=nombre_next_gen, subcampania=nombre_next_gen, tipo_negocio='NextGen', es_next_gen=True)
    antes = snapshot_modelo(asignacion)
    if 'grupo_facturacion' in data:
        asignacion.grupo_facturacion = str(data.get('grupo_facturacion') or '').strip() or None
    if 'segmento' in data:
        asignacion.segmento = str(data.get('segmento') or '').strip() or None
    valores_anteriores = filtros_asignacion(asignacion)
    nuevos_valores = {}
    campos_asociacion = ['cliente', 'gerente', 'jefe_site', 'campania', 'subcampania', 'tipo_negocio', 'es_next_gen']
    vigencia_desde_raw = data.get('vigencia_desde')
    vigencia_desde = mes_valido(vigencia_desde_raw) if vigencia_desde_raw else None

    for campo in campos_asociacion:
        if campo in data:
            if campo == 'es_next_gen':
                nuevos_valores[campo] = bool(data.get(campo))
                continue
            valor = str(data.get(campo) or '').strip()
            if campo == 'tipo_negocio':
                nuevos_valores[campo] = valor or None
                continue
            if not valor:
                return jsonify({'success': False, 'errores': [f'{campo} es obligatorio']}), 400
            nuevos_valores[campo] = valor

    if nuevos_valores:
        valores_finales = {**valores_anteriores, **nuevos_valores}
        if not valores_finales.get('es_next_gen'):
            normalizar_identidad_campania(valores_finales)
        if vigencia_desde_raw and not vigencia_desde:
            return jsonify({'success': False, 'errores': ['El mes de vigencia debe tener formato YYYY-MM']}), 400
        if vigencia_desde:
            asignacion_nueva, creada = obtener_o_crear_asignacion(valores_finales)
            asignacion_nueva.grupo_facturacion = asignacion.grupo_facturacion
            asignacion_nueva.segmento = asignacion.segmento
            anio_vigencia, mes_vigencia = (int(parte) for parte in vigencia_desde.split('-'))
            if mes_vigencia == 1:
                vigencia_anterior = f'{anio_vigencia - 1:04d}-12'
            else:
                vigencia_anterior = f'{anio_vigencia:04d}-{mes_vigencia - 1:02d}'

            # La identidad comercial permanece; gerente y jefe pueden cambiar.
            # Cerramos cualquier versión que cubra el mes anterior y abrimos la
            # versión seleccionada desde la fecha indicada.
            versiones = AsignacionComercial.query.filter_by(
                cliente=valores_finales['cliente'],
                campania=valores_finales['campania'],
                subcampania=valores_finales['subcampania'],
                tipo_negocio=valores_finales.get('tipo_negocio'),
                es_next_gen=bool(valores_finales.get('es_next_gen')),
                activa=True,
            ).all()
            for version in versiones:
                if version.id == asignacion_nueva.id:
                    continue
                if (not version.vigencia_desde or version.vigencia_desde <= vigencia_anterior) and (
                    not version.vigencia_hasta or version.vigencia_hasta >= vigencia_desde
                ):
                    version.vigencia_hasta = vigencia_anterior
            asignacion_nueva.vigencia_desde = vigencia_desde
            asignacion_nueva.vigencia_hasta = None
            # Se identifica el servicio por sus dimensiones estables. Así una
            # segunda corrección de vigencia también alcanza filas que ya habían
            # recibido otro gerente o jefe en una edición anterior.
            registros_asociados = Facturacion2026.query.filter_by(
                cliente=valores_finales['cliente'],
                campania=valores_finales['campania'],
                subcampania=valores_finales['subcampania'],
                tipo_negocio=valores_finales.get('tipo_negocio'),
                es_next_gen=bool(valores_finales.get('es_next_gen')),
            ).filter(Facturacion2026.mes >= vigencia_desde).all()
            for registro in registros_asociados:
                for campo, valor in valores_finales.items():
                    setattr(registro, campo, valor)

            despues = snapshot_modelo(asignacion_nueva)
            cambios = cambios_entre(antes, despues)
            detalle = {
                'vigencia_desde': vigencia_desde,
                'asignacion_origen_id': asignacion.id,
                'registros_actualizados': len(registros_asociados),
                'cambios': cambios,
            }
            registrar_historial(
                'creacion' if creada else 'edicion',
                'asignacion',
                asignacion_nueva.id,
                f'Asociacion vigente desde {vigencia_desde}: {asignacion_nueva.label}',
                antes=antes,
                despues=despues,
                detalle=serializar_json(detalle),
            )
            db.session.commit()
            db.session.refresh(asignacion_nueva)
            return jsonify({
                'success': True,
                'mensaje': f'Asociacion aplicada desde {vigencia_desde}. El historico anterior no se modifico.',
                'asignacion': asignacion_nueva.to_dict(),
                'asignacion_original': antes,
                'vigencia_desde': vigencia_desde,
                'registros_actualizados': len(registros_asociados),
                'cambios': cambios,
            })

        duplicada = AsignacionComercial.query.filter_by(**valores_finales).filter(
            AsignacionComercial.id != asignacion.id
        ).first()
        if duplicada:
            return jsonify({'success': False, 'errores': ['Ya existe otra asociación con esos datos']}), 400

        registros_asociados = Facturacion2026.query.filter_by(**valores_anteriores).all()
        for registro in registros_asociados:
            for campo, valor in valores_finales.items():
                setattr(registro, campo, valor)
        for campo, valor in valores_finales.items():
            setattr(asignacion, campo, valor)
        asignacion.campania_catalogo = obtener_o_crear_campania(
            valores_finales['cliente'], valores_finales['campania']
        )
    else:
        registros_asociados = []

    if 'activa' in data:
        asignacion.activa = bool(data['activa'])
    db.session.flush()
    despues = snapshot_modelo(asignacion)
    cambios = cambios_entre(antes, despues)
    if cambios:
        registrar_historial(
            'edicion',
            'asignacion',
            asignacion.id,
            f'Asociacion actualizada: {asignacion.label}',
            antes=antes,
            despues=despues,
            detalle=serializar_json(cambios),
        )
    db.session.commit()
    db.session.refresh(asignacion)
    return jsonify({
        'success': True,
        'mensaje': 'Asociacion actualizada correctamente',
        'asignacion': asignacion.to_dict(),
        'registros_actualizados': len(registros_asociados),
        'cambios': cambios,
    })


@main_bp.route('/api/asignaciones/<int:asignacion_id>', methods=['DELETE'])
@eliminacion_requerida
def api_eliminar_asignacion(asignacion_id):
    data = request.get_json() or {}
    if not validar_confirmacion_accion(data):
        return jsonify({'success': False, 'errores': ['La confirmacion no es valida']}), 403

    asignacion = AsignacionComercial.query.get_or_404(asignacion_id)
    antes = snapshot_modelo(asignacion)
    registros_asociados = query_por_asignacion(asignacion).all()
    registrar_historial(
        'eliminacion',
        'asignacion',
        asignacion.id,
        f'Asociacion eliminada: {asignacion.label}',
        antes=antes,
        detalle=f'Se elimino la asociacion y {len(registros_asociados)} carga(s) vinculadas.',
    )
    for registro in registros_asociados:
        db.session.delete(registro)
    db.session.delete(asignacion)
    db.session.commit()
    return jsonify({
        'success': True,
        'mensaje': 'Asociación eliminada',
        'registros_eliminados': len(registros_asociados)
    })


@main_bp.route('/api/seed', methods=['POST'])
@admin_requerido
def api_seed():
    """Endpoint para cargar datos de ejemplo"""
    from app.models import Facturacion2026
    
    # Verificar si ya hay datos
    if Facturacion2026.query.first():
        return jsonify({'success': False, 'mensaje': 'Ya existen datos en la base de datos'}), 400
    
    datos_seed = [
        # Enero 2026
        {'fecha': '2026-01-05', 'cliente': 'Acme Corp', 'tipo_jornada': 'Diurna', 
         'horas_objetivo': 160, 'horas_facturadas': 165, 'valor_hora': 45, 'tarifacion': None, 
         'bonos': 200, 'penalizaciones': 0, 'netx_gen': 50, 'otros': 0},
        {'fecha': '2026-01-12', 'cliente': 'Tech Solutions', 'tipo_jornada': 'Nocturna', 
         'horas_objetivo': 80, 'horas_facturadas': 75, 'valor_hora': 50, 'tarifacion': None, 
         'bonos': 0, 'penalizaciones': 100, 'netx_gen': 0, 'otros': 25},
        {'fecha': '2026-01-20', 'cliente': 'Global Services', 'tipo_jornada': 'Feriado', 
         'horas_objetivo': 160, 'horas_facturadas': 160, 'valor_hora': 42, 'tarifacion': 48, 
         'bonos': 150, 'penalizaciones': 0, 'netx_gen': 0, 'otros': 0},
        
        # Febrero 2026
        {'fecha': '2026-02-03', 'cliente': 'Acme Corp', 'tipo_jornada': 'Capacitación', 
         'horas_objetivo': 160, 'horas_facturadas': 170, 'valor_hora': 45, 'tarifacion': None, 
         'bonos': 350, 'penalizaciones': 0, 'netx_gen': 100, 'otros': 0},
        {'fecha': '2026-02-10', 'cliente': 'Tech Solutions', 'tipo_jornada': 'Diurnas Feriado', 
         'horas_objetivo': 80, 'horas_facturadas': 82, 'valor_hora': 50, 'tarifacion': None, 
         'bonos': 50, 'penalizaciones': 0, 'netx_gen': 0, 'otros': 0},
        {'fecha': '2026-02-18', 'cliente': 'Innovate Ltd', 'tipo_jornada': 'Nocturnas Feriado', 
         'horas_objetivo': 160, 'horas_facturadas': 155, 'valor_hora': 55, 'tarifacion': None, 
         'bonos': 0, 'penalizaciones': 150, 'netx_gen': 0, 'otros': 50},
        
        # Marzo 2026
        {'fecha': '2026-03-02', 'cliente': 'Global Services', 'tipo_jornada': 'horas líder', 
         'horas_objetivo': 160, 'horas_facturadas': 168, 'valor_hora': 42, 'tarifacion': 48, 
         'bonos': 280, 'penalizaciones': 0, 'netx_gen': 75, 'otros': 0},
        {'fecha': '2026-03-09', 'cliente': 'Acme Corp', 'tipo_jornada': 'radio', 
         'horas_objetivo': 160, 'horas_facturadas': 160, 'valor_hora': 45, 'tarifacion': None, 
         'bonos': 100, 'penalizaciones': 0, 'netx_gen': 0, 'otros': 0},
        {'fecha': '2026-03-16', 'cliente': 'Tech Solutions', 'tipo_jornada': 'Diurna', 
         'horas_objetivo': 80, 'horas_facturadas': 78, 'valor_hora': 50, 'tarifacion': None, 
         'bonos': 0, 'penalizaciones': 50, 'netx_gen': 0, 'otros': 0},
        {'fecha': '2026-03-23', 'cliente': 'Digital Dynamics', 'tipo_jornada': 'Nocturna', 
         'horas_objetivo': 160, 'horas_facturadas': 172, 'valor_hora': 52, 'tarifacion': None, 
         'bonos': 400, 'penalizaciones': 0, 'netx_gen': 150, 'otros': 0},
        
        # Abril 2026
        {'fecha': '2026-04-06', 'cliente': 'Innovate Ltd', 'tipo_jornada': 'Feriado', 
         'horas_objetivo': 160, 'horas_facturadas': 158, 'valor_hora': 55, 'tarifacion': None, 
         'bonos': 0, 'penalizaciones': 55, 'netx_gen': 0, 'otros': 0},
        {'fecha': '2026-04-13', 'cliente': 'Acme Corp', 'tipo_jornada': 'Capacitación', 
         'horas_objetivo': 160, 'horas_facturadas': 175, 'valor_hora': 45, 'tarifacion': None, 
         'bonos': 500, 'penalizaciones': 0, 'netx_gen': 200, 'otros': 0},
        {'fecha': '2026-04-20', 'cliente': 'Global Services', 'tipo_jornada': 'Diurnas Feriado', 
         'horas_objetivo': 160, 'horas_facturadas': 160, 'valor_hora': 42, 'tarifacion': 48, 
         'bonos': 150, 'penalizaciones': 0, 'netx_gen': 0, 'otros': 0},
    ]
    gerentes_por_cliente = {
        'Acme Corp': 'Laura Gomez',
        'Tech Solutions': 'Martin Perez',
        'Global Services': 'Sofia Alvarez',
        'Innovate Ltd': 'Diego Torres',
        'Digital Dynamics': 'Valeria Ruiz',
    }
    jefes_site_por_cliente = {
        'Acme Corp': 'Mariana Silva',
        'Tech Solutions': 'Roberto Diaz',
        'Global Services': 'Carolina Mendez',
        'Innovate Ltd': 'Pablo Rios',
        'Digital Dynamics': 'Natalia Castro',
    }
    campanias_por_cliente = {
        'Acme Corp': ('Retencion', 'Empresas premium'),
        'Tech Solutions': ('Soporte', 'Mesa tecnica'),
        'Global Services': ('Operacion 2026', 'Backoffice regional'),
        'Innovate Ltd': ('Crecimiento', 'Nuevas cuentas'),
        'Digital Dynamics': ('Transformacion', 'Automatizacion'),
    }
    
    try:
        for d in datos_seed:
            fecha = datetime.strptime(d['fecha'], '%Y-%m-%d').date()
            mes = fecha.strftime('%Y-%m')
            
            registro = Facturacion2026(
                fecha=fecha,
                mes=mes,
                cliente=d['cliente'],
                gerente=d.get('gerente') or gerentes_por_cliente.get(d['cliente'], 'Sin asignar'),
                jefe_site=d.get('jefe_site') or jefes_site_por_cliente.get(d['cliente'], 'Sin asignar'),
                campania=d.get('campania') or campanias_por_cliente.get(d['cliente'], ('Operacion 2026', 'General'))[0],
                subcampania=d.get('subcampania') or campanias_por_cliente.get(d['cliente'], ('Operacion 2026', 'General'))[1],
                tipo_jornada=d['tipo_jornada'],
                horas_objetivo=d['horas_objetivo'],
                horas_facturadas=d['horas_facturadas'],
                valor_hora_objetivo=d.get('valor_hora_objetivo', d['valor_hora']),
                valor_hora=d['valor_hora'],
                tarifacion=d['tarifacion'],
                importe_fijo=d.get('importe_fijo'),
                variable_productivo=d.get('variable_productivo', 0),
                bonos=d['bonos'],
                penalizaciones=d['penalizaciones'],
                netx_gen=d['netx_gen'],
                otros=d['otros']
            )
            db.session.add(registro)

            campania, subcampania = campanias_por_cliente.get(d['cliente'], ('Operacion 2026', 'General'))
            existe_asignacion = AsignacionComercial.query.filter_by(
                cliente=d['cliente'],
                gerente=gerentes_por_cliente.get(d['cliente'], 'Sin asignar'),
                jefe_site=jefes_site_por_cliente.get(d['cliente'], 'Sin asignar'),
                campania=campania,
                subcampania=subcampania
            ).first()
            if not existe_asignacion:
                campania_catalogo = obtener_o_crear_campania(d['cliente'], campania)
                db.session.add(AsignacionComercial(
                    campania_catalogo=campania_catalogo,
                    cliente=d['cliente'],
                    gerente=gerentes_por_cliente.get(d['cliente'], 'Sin asignar'),
                    jefe_site=jefes_site_por_cliente.get(d['cliente'], 'Sin asignar'),
                    campania=campania,
                    subcampania=subcampania
                ))
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'mensaje': f'Se cargaron {len(datos_seed)} registros de ejemplo'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'errores': [str(e)]}), 500


@main_bp.route('/api/clientes', methods=['GET'])
@login_requerido
def api_clientes():
    """Endpoint para obtener lista de clientes únicos"""
    clientes = aplicar_filtros(Facturacion2026.query).with_entities(
        Facturacion2026.cliente
    ).distinct().order_by(Facturacion2026.cliente).all()
    return jsonify({
        'success': True,
        'clientes': [c[0] for c in clientes]
    })


# Endpoint para obtener lista de gerentes únicos
@main_bp.route('/api/gerentes', methods=['GET'])
@login_requerido
def api_gerentes():
    gerentes = aplicar_filtros(Facturacion2026.query).with_entities(
        Facturacion2026.gerente
    ).distinct().order_by(Facturacion2026.gerente).all()
    return jsonify({
        'success': True,
        'gerentes': [g[0] for g in gerentes if g[0]]
    })


@main_bp.route('/api/meses', methods=['GET'])
@login_requerido
def api_meses():
    """Endpoint para obtener lista de meses disponibles"""
    meses = aplicar_filtros(Facturacion2026.query).with_entities(
        Facturacion2026.mes
    ).distinct().order_by(Facturacion2026.mes).all()
    return jsonify({
        'success': True,
        'meses': [m[0] for m in meses]
    })
