"""Reproducible generator for the 5 synthetic Spanish municipal PDFs in sample_docs/.

All content is 100% synthetic for the fictional "Ayuntamiento de Ejemplo" and contains
zero real municipal, personal, or third-party data.

Usage:
    uv run python -m scripts.generate_sample_pdfs
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from fpdf import FPDF


@dataclass(frozen=True)
class SampleDocSpec:
    filename: str
    title: str
    doc_family: str
    year: int
    subtitle: str
    expected_vigente: bool
    sections: tuple[tuple[str, str], ...]


SAMPLE_DOCS: tuple[SampleDocSpec, ...] = (
    SampleDocSpec(
        filename="ordenanza_fiscal_vados_2025.pdf",
        title="Ordenanza Fiscal Reguladora de la Tasa de Vados (Ejercicio 2025)",
        doc_family="ordenanza_fiscal_vados",
        year=2025,
        subtitle="AYUNTAMIENTO DE EJEMPLO — TEXTO VIGENTE DURANTE EL EJERCICIO 2025 (HISTÓRICO)",
        expected_vigente=False,
        sections=(
            (
                "Preámbulo",
                "El Pleno del Ayuntamiento de Ejemplo aprobó para el ejercicio fiscal 2025 la presente "
                "Ordenanza Fiscal reguladora de la tasa por entrada de vehículos a través de las aceras "
                "y reservas de vía pública para aparcamiento exclusivo, parada de vehículos y carga y descarga "
                "de mercancías de cualquier clase.",
            ),
            (
                "Artículo 1. Objeto y ámbito de aplicación",
                "Constituye el objeto de esta ordenanza la regulación de la tasa municipal por el "
                "aprovechamiento especial del dominio público local derivado de la entrada y salida de "
                "vehículos a través de las aceras mediante vado señalizado en el término municipal del "
                "Ayuntamiento de Ejemplo durante el ejercicio 2025.",
            ),
            (
                "Artículo 2. Hecho imponible",
                "El hecho imponible está constituido por la utilización privativa o el aprovechamiento "
                "especial de terrenos de uso público local mediante el paso de vehículos sobre aceras o "
                "calzadas, exista o no modificación física del bordillo, así como la reserva de espacio "
                "frente a inmuebles, garajes particulares, comunidades de propietarios o locales comerciales.",
            ),
            (
                "Artículo 3. Sujetos pasivos",
                "Son sujetos pasivos en concepto de contribuyentes las personas físicas o jurídicas y las "
                "entidades a que se refiere la Ley General Tributaria que disfruten, utilicen o aprovechen "
                "especialmente el dominio público local en beneficio particular, ya sean propietarios, "
                "arrendatarios o comunidades de propietarios del inmueble servido por el vado.",
            ),
            (
                "Artículo 4. Cuota tributaria y tarifas 2025",
                "Las tarifas anuales aplicables durante el ejercicio 2025 se determinan en función de la "
                "categoría fiscal de la vía pública y de los metros lineales de acceso autorizados:\n"
                "- Zona A (Centro y eje comercial): 38,00 euros por metro lineal y año (mínimo 3 metros lineales).\n"
                "- Zona B (Residencial consolidado): 27,50 euros por metro lineal y año (mínimo 3 metros lineales).\n"
                "- Zona C (Polígonos industriales y periferia): 19,00 euros por metro lineal y año (mínimo 4 metros lineales).\n"
                "- Tasa de expedición y entrega de placa identificativa de vado (alta inicial): 28,00 euros.\n"
                "- Los vados comerciales con reserva permanente de 24 horas tienen un recargo del 15% sobre la tarifa anual.",
            ),
            (
                "Artículo 5. Bonificaciones fiscales 2025",
                "Durante el ejercicio 2025 podrán aplicarse las siguientes bonificaciones previa solicitud:\n"
                "- Bonificación del 40% para viviendas unifamiliares cuyo titular posea tarjeta de "
                "estacionamiento para personas con movilidad reducida (PMR).\n"
                "- Bonificación del 20% para garajes comunitarios que acrediten puntos de recarga para "
                "vehículos eléctricos de uso común.",
            ),
            (
                "Artículo 6. Devengo y gestión del cobro",
                "El periodo impositivo coincide con el año natural 2025. El cobro en periodo voluntario se "
                "realizará del 1 de mayo al 30 de junio de 2025. En las altas nuevas, la cuota se prorrateará "
                "por trimestres naturales completos mediante autoliquidación Modelo 304.",
            ),
        ),
    ),
    SampleDocSpec(
        filename="ordenanza_fiscal_vados_2026.pdf",
        title="Ordenanza Fiscal Reguladora de la Tasa de Vados (Ejercicio 2026)",
        doc_family="ordenanza_fiscal_vados",
        year=2026,
        subtitle="AYUNTAMIENTO DE EJEMPLO — TEXTO REFUNDIDO VIGENTE DESDE EL 1 DE ENERO DE 2026",
        expected_vigente=True,
        sections=(
            (
                "Preámbulo",
                "El Pleno del Ayuntamiento de Ejemplo aprueba la actualización de la Ordenanza Fiscal "
                "reguladora de la tasa por entrada de vehículos a través de las aceras (vados) para el "
                "ejercicio 2026, actualizando tarifas, ampliando bonificaciones sociales y de movilidad "
                "eléctrica, y derogando expresamente el texto correspondiente al ejercicio 2025.",
            ),
            (
                "Artículo 1. Objeto y fundamento legal",
                "En uso de las facultades concedidas por la normativa de haciendas locales, el Ayuntamiento "
                "de Ejemplo establece y exige para el ejercicio 2026 la tasa por entrada de vehículos a través "
                "de las aceras y reservas de vía pública para acceso a garajes, locales y fincas.",
            ),
            (
                "Artículo 2. Hecho imponible y modalidades de vado",
                "Constituye el hecho imponible el aprovechamiento especial del dominio público local para la "
                "entrada y salida de vehículos sobre las aceras. Se distinguen dos modalidades:\n"
                "1. Vado permanente (24 horas todos los días del año).\n"
                "2. Vado en horario laboral (de lunes a viernes, de 08:00 a 20:00 horas, aplicable a talleres, "
                "almacenes y comercios).",
            ),
            (
                "Artículo 3. Sujetos pasivos y obligados tributarios",
                "Son sujetos pasivos contribuyentes las personas físicas o jurídicas, comunidades de "
                "propietarios o entidades sin personalidad jurídica a cuyo favor se otorgue la licencia de vado "
                "o quienes se beneficien del aprovechamiento especial del acceso.",
            ),
            (
                "Artículo 4. Cuota tributaria y tarifas 2026",
                "Las tarifas anuales vigentes desde el 1 de enero de 2026 se fijan según la zona fiscal de la "
                "calle y el ancho autorizado del acceso en metros lineales:\n"
                "- Zona A (Centro y eje comercial): 45,00 euros por metro lineal y año (mínimo facturable: 3 metros lineales).\n"
                "- Zona B (Residencial consolidado): 32,00 euros por metro lineal y año (mínimo facturable: 3 metros lineales).\n"
                "- Zona C (Polígonos industriales y diseminado): 22,50 euros por metro lineal y año (mínimo facturable: 4 metros lineales).\n"
                "- Tasa única de expedición y entrega de placa homologada de vado (alta): 35,00 euros.\n"
                "- Reducción por modalidad laboral: los vados solicitados únicamente en horario laboral "
                "(lunes a viernes de 08:00 a 20:00 horas) disfrutan de una reducción del 30% sobre la cuota anual correspondiente.",
            ),
            (
                "Artículo 5. Bonificaciones fiscales 2026",
                "Previa solicitud acreditada antes del inicio del ejercicio o en el momento del alta, se "
                "concederán las siguientes bonificaciones no acumulables:\n"
                "- Bonificación del 50% en la cuota anual para viviendas particulares en las que resida al "
                "menos un titular de tarjeta oficial de estacionamiento para personas con movilidad reducida (PMR).\n"
                "- Bonificación del 25% en la cuota anual para garajes comunitarios que acrediten al menos "
                "dos puntos de recarga de vehículo eléctrico operativos y legalizados.",
            ),
            (
                "Artículo 6. Periodo impositivo, devengo y forma de pago",
                "El periodo impositivo coincide con el año natural 2026 y la tasa se devenga el 1 de enero "
                "de cada año. En los nuevos vados la cuota anual se prorrateará por trimestres naturales.\n"
                "El pago en periodo voluntario se efectuará del 1 de abril al 30 de junio de 2026. "
                "Los contribuyentes que domicilien el recibo antes del 15 de febrero obtendrán un descuento "
                "adicional del 3% por domiciliación bancaria.",
            ),
            (
                "Artículo 7. Documentación fiscal y liquidación de alta",
                "Para tramitar el alta tributaria del vado deberá presentarse el impreso de autoliquidación "
                "Modelo 304 debidamente abonado, acompañado de la referencia catastral del inmueble y la "
                "medición acotada en metros lineales del rebaje de acera. La entrega de la placa homologada "
                "se realizará tras verificar el ingreso de la tasa de alta de 35,00 euros.",
            ),
            (
                "Disposición Derogatoria Única",
                "A partir del 1 de enero de 2026 queda expresamente derogada la Ordenanza Fiscal Reguladora "
                "de la Tasa de Vados del ejercicio 2025, así como cuantas disposiciones de igual o inferior "
                "rango se opongan a las tarifas y condiciones previstas en la presente ordenanza.",
            ),
        ),
    ),
    SampleDocSpec(
        filename="ordenanza_ruidos_obras_menores_2026.pdf",
        title="Ordenanza Municipal de Protección contra Ruidos y Obras Menores (2026)",
        doc_family="ordenanza_ruidos_obras",
        year=2026,
        subtitle="AYUNTAMIENTO DE EJEMPLO — NORMATIVA VIGENTE 2026",
        expected_vigente=True,
        sections=(
            (
                "Preámbulo",
                "La presente ordenanza regula la prevención de la contaminación acústica en edificaciones "
                "residenciales y establece el régimen de horarios, límites sonoros y obligaciones aplicables "
                "a la ejecución de obras menores en el Ayuntamiento de Ejemplo.",
            ),
            (
                "Artículo 1. Objeto y ámbito de aplicación",
                "Esta ordenanza tiene por objeto proteger el descanso vecinal y establecer las condiciones "
                "técnicas, horarios y requisitos que deben cumplir las obras menores y los trabajos domésticos "
                "o profesionales susceptibles de producir ruidos y vibraciones en suelo urbano.",
            ),
            (
                "Artículo 2. Definición y catálogo de obras menores",
                "Se consideran obras menores aquellas reformas de escasa entidad constructiva y sencillez "
                "técnica que NO afectan a la estructura portante, cimentación, fachada protegida, cubierta "
                "común ni incrementan la superficie o edificabilidad, y cuyo Presupuesto de Ejecución Material "
                "(PEM) sea inferior a 30.000 euros.\n"
                "Incluyen expresamente: alicatados, pintura, sustitución de suelos, renovación interior de "
                "fontanería o electricidad, cambio de carpintería interior o ventanas manteniendo estética de "
                "fachada, y modificación de tabiquería no portante.\n"
                "Las actuaciones que afecten a elementos estructurales o fachadas protegidas quedan excluidas "
                "y requieren licencia de obra mayor con proyecto técnico visado.",
            ),
            (
                "Artículo 3. Horario permitido para obras menores y trabajos ruidosos",
                "Los trabajos de obras menores que generen ruido o vibraciones deberán ajustarse estrictamente "
                "a los siguientes horarios:\n"
                "- Lunes a viernes laborables: de 08:00 a 20:00 horas. No obstante, el uso de maquinaria de "
                "percusión, martillos demoledores, rozadoras o sierras radiales queda restringido a las franjas "
                "de 09:00 a 14:00 horas y de 16:00 a 19:00 horas.\n"
                "- Sábados no festivos: de 09:30 a 14:00 horas. Queda expresamente prohibido el uso de martillos "
                "neumáticos, percutores o maquinaria pesada los sábados.\n"
                "- Domingos y festivos: queda totalmente prohibida la ejecución de cualquier obra que produzca "
                "ruidos o vibraciones durante las 24 horas.\n"
                "Excepción de emergencia: únicamente se permiten intervenciones urgentes fuera de horario por "
                "averías graves de suministros básicos (agua, gas o electricidad) que supongan riesgo de daño, "
                "debiendo notificarse previamente a la Policía Local.",
            ),
            (
                "Artículo 4. Límites máximos de niveles sonoros transmitidos",
                "Los niveles sonoros máximos transmitidos al interior de viviendas colindantes no podrán superar "
                "en ningún caso los siguientes umbrales medidos en decibelios ponderados A (dBA):\n"
                "- Periodo diurno (08:00 a 20:00 horas): máximo 45 dBA en estancias habitables y 40 dBA en dormitorios.\n"
                "- Periodo vespertino (20:00 a 23:00 horas): máximo 35 dBA en estancias habitables y 30 dBA en dormitorios.\n"
                "- Periodo nocturno (23:00 a 08:00 horas): máximo 30 dBA en estancias habitables y 25 dBA en dormitorios.",
            ),
            (
                "Artículo 5. Señalización y gestión de residuos de obra",
                "Todo promotor de una obra menor está obligado a:\n"
                "1. Colocar en lugar visible del portal o acceso al edificio una copia del justificante de "
                "Declaración Responsable de Obra Menor indicando fechas previstas, horario autorizado y teléfono "
                "de contacto del responsable.\n"
                "2. Prohibición de residuos en contenedores urbanos: queda terminantemente prohibido depositar "
                "escombros o restos de obra en los contenedores de basura doméstica.\n"
                "3. Los residuos deberán retirarse mediante sacos homologados o contenedores de obra con "
                "autorización municipal previa de ocupación de vía pública y entregarse a gestor autorizado.",
            ),
            (
                "Artículo 6. Régimen sancionador",
                "El incumplimiento de los horarios, límites de decibelios o normas de señalización se sancionará "
                "conforme a la siguiente graduación:\n"
                "- Infracciones leves (falta de cartel informativo o exceso horario inferior a 30 minutos): multa de hasta 750 euros.\n"
                "- Infracciones graves (uso de maquinaria prohibida en sábado, superación de hasta 6 dBA sobre el límite o ejecución de obras en domingo): multa de 751 a 1.500 euros.\n"
                "- Infracciones muy graves (reincidencia grave, superación de más de 6 dBA en horario nocturno o desacato a orden de paralización): multa de 1.501 a 3.000 euros y paralización inmediata de la obra.",
            ),
        ),
    ),
    SampleDocSpec(
        filename="catalogo_tramites_municipales_2026.pdf",
        title="Catálogo de Trámites y Procedimientos Municipales (2026)",
        doc_family="catalogo_tramites",
        year=2026,
        subtitle="AYUNTAMIENTO DE EJEMPLO — GUÍA OFICIAL DE ATENCIÓN CIUDADANA 2026",
        expected_vigente=True,
        sections=(
            (
                "Preámbulo",
                "Este catálogo compendia las fichas informativas de los trámites municipales más solicitados "
                "en el Ayuntamiento de Ejemplo durante 2026, detallando el órgano gestor, la documentación "
                "obligatoria, los plazos máximos de resolución y los enlaces de la Sede Electrónica.",
            ),
            (
                "Ficha 1. Solicitud de Vado Permanente (Entrada y Salida de Vehículos)",
                "Órgano gestor: Área de Movilidad y Vía Pública.\n"
                "Descripción: Autorización municipal para la reserva de paso de vehículos a través de la acera "
                "hacia garajes particulares, comunidades de vecinos o locales comerciales.\n"
                "Documentación requerida:\n"
                "1. Documento de identidad del solicitante (DNI, NIE o CIF) y acreditación de representación en su caso.\n"
                "2. Escritura de propiedad del inmueble o contrato de arrendamiento acompañado de autorización "
                "escrita del propietario.\n"
                "3. Plano acotado a escala 1:50 del garaje y del ancho exacto del acceso expresado en metros lineales.\n"
                "4. Fotografía actualizada en color de la fachada y del tramo de acera afectado.\n"
                "5. Licencia de primera ocupación, licencia de actividad o declaración de uso de garaje.\n"
                "6. Justificante de pago de la autoliquidación Modelo 304 (tasa de alta y placa conforme a la "
                "Ordenanza Fiscal de Vados vigente).\n"
                "Plazo máximo de resolución: 30 días hábiles desde la presentación completa (silencio administrativo negativo).\n"
                "Canal de tramitación: Sede Electrónica en https://sede.ayuntamiento-ejemplo.es/tramites/vado-permanente "
                "o presencialmente en el Registro General con cita previa.",
            ),
            (
                "Ficha 2. Declaración Responsable de Obra Menor",
                "Órgano gestor: Gerencia Municipal de Urbanismo.\n"
                "Descripción: Comunicación habilitante para ejecutar reformas interiores sin afección estructural "
                "y con Presupuesto de Ejecución Material (PEM) inferior a 30.000 euros.\n"
                "Documentación requerida:\n"
                "1. Formulario normalizado DR-02 debidamente firmado.\n"
                "2. DNI o NIE del promotor o representante legal.\n"
                "3. Memoria descriptiva breve de los trabajos a ejecutar y plano o croquis de distribución si cambia tabiquería.\n"
                "4. Presupuesto detallado desglosado por partidas (PEM inferior a 30.000 euros).\n"
                "5. Referencia catastral del inmueble.\n"
                "6. Justificante de abono del ICIO (3,5% sobre el PEM) y de la tasa urbanística de tramitación (40,00 euros).\n"
                "Plazo y efectos: La presentación completa habilita el inicio de las obras desde el día siguiente "
                "a su registro, sin perjuicio de la comprobación técnica municipal en el plazo de 15 días hábiles.\n"
                "Canal de tramitación: https://sede.ayuntamiento-ejemplo.es/tramites/obra-menor.",
            ),
            (
                "Ficha 3. Certificado y Volante de Empadronamiento",
                "Órgano gestor: Oficina de Estadística y Padrón Municipal.\n"
                "Descripción: Acreditación oficial de residencia y domicilio habitual en el municipio (volante "
                "informativo o certificado individual, colectivo o histórico).\n"
                "Documentación requerida:\n"
                "1. DNI, NIE o pasaporte en vigor del interesado.\n"
                "2. Para altas o cambios de domicilio: escritura de propiedad o contrato de alquiler en vigor "
                "(con duración mínima de 6 meses) junto con el último recibo de suministro de agua, luz o gas.\n"
                "3. Si conviven menores de edad: libro de familia o certificado literal de nacimiento y autorización "
                "firmada de ambos progenitores cuando no se empadronen ambos en el mismo domicilio.\n"
                "Plazo de expedición: Inmediato mediante descarga directa en la Sede Electrónica (con certificado "
                "digital o Cl@ve) para volantes y certificados individuales; 3 días hábiles para certificados "
                "históricos o colectivos.\n"
                "Coste del trámite: Gratuito (0,00 euros).\n"
                "Canal de tramitación: https://sede.ayuntamiento-ejemplo.es/tramites/empadronamiento.",
            ),
            (
                "Ficha 4. Licencia de Instalación de Terraza en Vía Pública",
                "Órgano gestor: Área de Comercio y Ocupación de Vía Pública.\n"
                "Descripción: Autorización municipal anual o de temporada para instalar mesas, sillas y elementos "
                "auxiliares de establecimientos de hostelería en la vía pública.\n"
                "Documentación requerida:\n"
                "1. Licencia de apertura o declaración responsable de actividad hostelera en vigor.\n"
                "2. Plano acotado a escala 1:100 detallando superficie en metros cuadrados, número máximo de mesas "
                "y sillas, y acreditación de un paso libre peatonal mínimo de 1,80 metros.\n"
                "3. Póliza y recibo al corriente del seguro de responsabilidad civil con cobertura mínima de 300.000 euros.\n"
                "4. Certificado de estar al corriente de pagos tributarios con el Ayuntamiento de Ejemplo.\n"
                "Plazo máximo de resolución: 20 días hábiles previos al inicio de la temporada.\n"
                "Canal de tramitación: https://sede.ayuntamiento-ejemplo.es/tramites/licencia-terraza.",
            ),
        ),
    ),
    SampleDocSpec(
        filename="bando_verano_terrazas_2026.pdf",
        title="Bando Municipal de Horarios de Terrazas — Temporada de Verano 2026",
        doc_family="bando_terrazas",
        year=2026,
        subtitle="AYUNTAMIENTO DE EJEMPLO — ALCALDÍA-PRESIDENCIA (TEMPORADA ESTIVAL 2026)",
        expected_vigente=True,
        sections=(
            (
                "Preámbulo",
                "La Alcaldía-Presidencia del Ayuntamiento de Ejemplo hace saber a los titulares de "
                "establecimientos de hostelería y a la ciudadanía en general las normas especiales de horario "
                "y convivencia aplicables a las terrazas autorizadas en la vía pública durante la temporada "
                "estival de 2026.",
            ),
            (
                "Artículo 1. Periodo de vigencia estacional",
                "Las medidas y horarios ampliados previstos en el presente Bando regirán exclusivamente desde "
                "el 15 de junio hasta el 15 de septiembre de 2026, ambos inclusive. Fuera de este periodo "
                "estacional volverá a aplicarse el horario ordinario general con cierre máximo a las 23:00 horas.",
            ),
            (
                "Artículo 2. Horarios ampliados de verano",
                "Durante la temporada estival (15 de junio a 15 de septiembre de 2026), las terrazas con "
                "licencia vigente podrán permanecer abiertas en los siguientes tramos horarios:\n"
                "- De domingo a jueves: apertura desde las 08:00 horas y cierre máximo a las 00:30 horas.\n"
                "- Viernes, sábados y vísperas de festivo: apertura desde las 08:00 horas y cierre máximo a las 01:30 horas.\n"
                "Retirada del mobiliario: los titulares dispondrán de un margen máximo de 30 minutos tras la "
                "hora de cierre para recoger y apilar mesas y sillas de forma silenciosa, quedando prohibido "
                "arrastrar el mobiliario por el pavimento.",
            ),
            (
                "Artículo 3. Zonas Acústicamente Saturadas (ZAS) y excepciones festivas",
                "Se establecen las siguientes reglas especiales por ubicación y calendario:\n"
                "1. Zonas Acústicamente Saturadas (ZAS): en los tramos declarados ZAS (Plaza del Mercado y "
                "Calle Mayor), la hora máxima de cierre estival se adelanta 30 minutos respecto al horario "
                "general de verano, fijándose a las 00:00 horas de domingo a jueves y a las 01:00 horas los "
                "viernes, sábados y vísperas de festivo.\n"
                "2. Fiestas Patronales: del 14 al 18 de agosto de 2026, ambos inclusive, el horario máximo de "
                "cierre de todas las terrazas del municipio se amplía excepcionalmente hasta las 02:30 horas.",
            ),
            (
                "Artículo 4. Accesibilidad, convivencia y medidas cautelares",
                "1. Paso peatonal: todas las terrazas deberán respetar en todo momento un itinerario peatonal "
                "libre de obstáculos con un ancho mínimo de 1,80 metros.\n"
                "2. Sonido exterior: queda expresamente prohibida la instalación de altavoces, equipos de música "
                "o pantallas con audio orientado al exterior en la superficie de la terraza.\n"
                "3. Reincidencia: la comisión de dos infracciones acreditadas de exceso horario durante la "
                "misma temporada estival conllevará la suspensión temporal de la autorización de terraza "
                "durante 15 días naturales.",
            ),
        ),
    ),
)


def _find_unicode_ttf() -> tuple[Path | None, Path | None]:
    """Locate a clean Unicode TTF font pair (regular, bold) on Windows/Linux/macOS."""
    candidates = [
        (Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")),
        (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
        (Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"), Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")),
    ]
    for regular, bold in candidates:
        if regular.exists() and bold.exists():
            return regular, bold
    return None, None


class _MunicipalPDF(FPDF):
    def __init__(self, doc_title: str, font_family: str) -> None:
        super().__init__()
        self._doc_title = doc_title
        self._font_family = font_family
        self.set_auto_page_break(auto=True, margin=18)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font(self._font_family, size=8)
        self.set_text_color(110, 110, 110)
        self.cell(
            0,
            8,
            f"Ayuntamiento de Ejemplo — Página {self.page_no()} de {{nb}}",
            align="C",
        )


def _render_pdf(spec: SampleDocSpec, output_path: Path) -> None:
    regular_ttf, bold_ttf = _find_unicode_ttf()
    font_family = "CivicSans" if regular_ttf is not None else "Helvetica"

    pdf = _MunicipalPDF(doc_title=spec.title, font_family=font_family)
    if regular_ttf is not None and bold_ttf is not None:
        pdf.add_font("CivicSans", "", str(regular_ttf))
        pdf.add_font("CivicSans", "B", str(bold_ttf))

    pdf.alias_nb_pages()
    pdf.set_title(spec.title)
    pdf.set_author("Ayuntamiento de Ejemplo (Synthetic Corpus)")
    pdf.set_creation_date(datetime(spec.year, 1, 1, 0, 0, 0, tzinfo=UTC))

    pdf.add_page()
    pdf.set_text_color(20, 35, 60)
    pdf.set_font(font_family, "B", 11)
    pdf.multi_cell(0, 6, spec.subtitle)
    pdf.ln(2)

    pdf.set_font(font_family, "B", 15)
    pdf.multi_cell(0, 8, spec.title)
    pdf.ln(3)

    pdf.set_draw_color(180, 190, 205)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(5)

    for idx, (heading, body) in enumerate(spec.sections):
        # Introduce realistic multi-page layout so citations span multiple pages
        if idx > 0 and idx % 3 == 0:
            pdf.add_page()

        pdf.set_text_color(20, 35, 60)
        pdf.set_font(font_family, "B", 11.5)
        pdf.multi_cell(0, 6.5, heading)
        pdf.ln(1.5)

        pdf.set_text_color(30, 30, 30)
        pdf.set_font(font_family, "", 10.5)
        for paragraph in body.split("\n"):
            pdf.multi_cell(0, 5.8, paragraph)
            pdf.ln(1.2)
        pdf.ln(3)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(output_path))


def generate_all_sample_pdfs(output_dir: Path | str = "sample_docs") -> list[dict[str, object]]:
    """Generate all 5 synthetic municipal PDFs and write manifest.json."""
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    manifest: list[dict[str, object]] = []
    for spec in SAMPLE_DOCS:
        pdf_path = target_dir / spec.filename
        _render_pdf(spec, pdf_path)
        manifest.append(
            {
                "filename": spec.filename,
                "title": spec.title,
                "doc_family": spec.doc_family,
                "year": spec.year,
                "expected_vigente": spec.expected_vigente,
            }
        )

    manifest_path = target_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    manifest = generate_all_sample_pdfs()
    print(f"Generated {len(manifest)} synthetic municipal PDFs in sample_docs/:")
    for item in manifest:
        print(f"  - {item['filename']} ({item['doc_family']}, {item['year']})")


if __name__ == "__main__":
    main()
