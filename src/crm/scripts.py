from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from enum import Enum
import json

from src.models.lead import Lead, LeadStatus
from src.models.decision_maker import DecisionMaker, DecisionMakerRole
from src.models.business import Business


class ScriptType(str, Enum):
    COLD_CALL = "cold_call"
    VOICEMAIL = "voicemail"
    GATEKEEPER = "gatekeeper"
    FOLLOW_UP = "follow_up"
    OBJECTION_HANDLING = "objection_handling"
    CLOSING = "closing"
    EMAIL = "email"
    WHATSAPP = "whatsapp"


class ScriptVariable(str, Enum):
    CONTACT_NAME = "contact_name"
    CONTACT_ROLE = "contact_role"
    COMPANY_NAME = "company_name"
    COMPANY_VERTICAL = "company_vertical"
    COMPANY_CITY = "company_city"
    AGENT_NAME = "agent_name"
    PRODUCT_NAME = "product_name"
    VALUE_PROP = "value_prop"
    CALLBACK_TIME = "callback_time"
    MEETING_LINK = "meeting_link"


@dataclass
class Script:
    id: int
    name: str
    type: ScriptType
    vertical: Optional[str]  # None = universal
    role: Optional[DecisionMakerRole]  # None = all roles
    content: str  # Template with variables
    variables: List[ScriptVariable]
    is_active: bool = True
    version: str = "1.0"


# Default scripts
DEFAULT_SCRIPTS = [
    Script(
        id=1,
        name="Cold Call - Universal",
        type=ScriptType.COLD_CALL,
        vertical=None,
        role=None,
        content="""Olá, {contact_name}! Tudo bem?

Me chamo {agent_name} e estou entrando em contato da [SUA EMPRESA].

Vi que a {company_name} atua no segmento de {company_vertical} aqui em {company_city} e acredito que podemos ajudar bastante.

O motivo do meu contato é: [VALUE_PROP_PRINCIPAL - ex: ajudamos empresas como a sua a reduzir custos em 30% / aumentar vendas em 2x / automatizar processos manuais].

Você tem 2 minutinhos para eu te explicar rapidinho?""",
        variables=[
            ScriptVariable.CONTACT_NAME, ScriptVariable.CONTACT_ROLE,
            ScriptVariable.COMPANY_NAME, ScriptVariable.COMPANY_VERTICAL,
            ScriptVariable.COMPANY_CITY, ScriptVariable.AGENT_NAME,
            ScriptVariable.VALUE_PROP
        ]
    ),
    Script(
        id=2,
        name="Cold Call - Saúde (Clínicas/Consultórios)",
        type=ScriptType.COLD_CALL,
        vertical="saude",
        role=None,
        content="""Olá, Dr(a). {contact_name}!

Me chamo {agent_name} da [SUA EMPRESA]. Vi que o {company_name} é uma referência em {company_vertical} aqui em {company_city}.

A gente ajuda clínicas e consultórios a [VALUE_PROP_SAUDE - ex: reduzir no-shows em 40% / automatizar agendamento / melhorar experiência do paciente].

Sei que a agenda costuma ser corrida, mas vale a pena? Tenho um case de uma clínica similar que [RESULTADO_ESPECIFICO].""",
        variables=[
            ScriptVariable.CONTACT_NAME, ScriptVariable.COMPANY_NAME,
            ScriptVariable.COMPANY_VERTICAL, ScriptVariable.COMPANY_CITY,
            ScriptVariable.AGENT_NAME, ScriptVariable.VALUE_PROP
        ]
    ),
    Script(
        id=3,
        name="Cold Call - Tech/Software",
        type=ScriptType.COLD_CALL,
        vertical="tecnologia",
        role=DecisionMakerRole.CTO,
        content="""Oi, {contact_name}! {agent_name} aqui da [SUA EMPRESA].

Vi que vocês na {company_name} estão crescendo no setor de {company_vertical} e queria compartilhar algo relevante.

Ajudamos CTOs e heads de tech a [VALUE_PROP_TECH - ex: reduzir deploy time / melhorar observabilidade / escalar infra sem dor de cabeça].

Recentemente ajudamos uma empresa do mesmo porte a [METRICA_ESPECIFICA]. Faz sentido trocar uma ideia rápida?""",
        variables=[
            ScriptVariable.CONTACT_NAME, ScriptVariable.CONTACT_ROLE,
            ScriptVariable.COMPANY_NAME, ScriptVariable.COMPANY_VERTICAL,
            ScriptVariable.AGENT_NAME, ScriptVariable.VALUE_PROP
        ]
    ),
    Script(
        id=4,
        name="Voicemail - Universal",
        type=ScriptType.VOICEMAIL,
        vertical=None,
        role=None,
        content="""Olá, {contact_name}! Aqui é o {agent_name} da [SUA EMPRESA].

Deixei uma mensagem porque vi que a {company_name} faz um trabalho incrível em {company_vertical} e acredito que temos muito a agregar.

Meu WhatsApp é [SEU_WHATSAPP] - pode me chamar lá quando tiver um tempinho, ou me retorna aqui no {callback_time}.

Até mais!""",
        variables=[
            ScriptVariable.CONTACT_NAME, ScriptVariable.COMPANY_NAME,
            ScriptVariable.COMPANY_VERTICAL, ScriptVariable.AGENT_NAME,
            ScriptVariable.CALLBACK_TIME
        ]
    ),
    Script(
        id=5,
        name="Gatekeeper - Passar pela secretária",
        type=ScriptType.GATEKEEPER,
        vertical=None,
        role=None,
        content="""Bom dia! {agent_name} da [SUA EMPRESA].

Gostaria de falar com o {contact_name} ({contact_role}) sobre um assunto de [ASSUNTO_ESTRATEGICO - ex: parceria estratégica / otimização de custos / nova oportunidade].

É algo que ele(a) vai querer saber. Tem como transferir ou me dizer o melhor horário?""",
        variables=[
            ScriptVariable.CONTACT_NAME, ScriptVariable.CONTACT_ROLE,
            ScriptVariable.AGENT_NAME
        ]
    ),
    Script(
        id=6,
        name="Objeção - 'Não tenho tempo'",
        type=ScriptType.OBJECTION_HANDLING,
        vertical=None,
        role=None,
        content="""Entendo perfeitamente, {contact_name}. O tempo é o bem mais valioso hoje.

Por isso vou ser direto: em 30 segundos te explico o conceito e se não fizer sentido, a gente encerra por aqui, combinado?

[VALUE_PROP_30_SEGUNDOS]

Faz sentido agendar 15 min na semana que vem pra ver se vale a pena?""",
        variables=[
            ScriptVariable.CONTACT_NAME, ScriptVariable.VALUE_PROP
        ]
    ),
    Script(
        id=7,
        name="Objeção - 'Já tenho fornecedor'",
        type=ScriptType.OBJECTION_HANDLING,
        vertical=None,
        role=None,
        content="""Ótimo sinal! Significa que vocês já veem valor em [CATEGORIA_PRODUTO].

Só por curiosidade: o que você mais gosta no atual? E o que gostaria que fosse diferente?

[DIFERENCIAL_COMPETITIVO]

Muitas empresas usam a gente como complemento ou backup. Vale conhecer?""",
        variables=[
            ScriptVariable.VALUE_PROP
        ]
    ),
    Script(
        id=8,
        name="Objeção - 'Manda por e-mail/WhatsApp'",
        type=ScriptType.OBJECTION_HANDLING,
        vertical=None,
        role=None,
        content="""Sem problemas, {contact_name}! Vou mandar sim.

Mas me diz uma coisa: o que especificamente você gostaria de ver no material? Assim eu personalizo e não mando coisa genérica.

[PERGUNTA_QUALIFICADORA]

Seu WhatsApp é {contact_whatsapp}? Mando lá agora mesmo.""",
        variables=[
            ScriptVariable.CONTACT_NAME
        ]
    ),
    Script(
        id=9,
        name="Follow-up - Após voicemail",
        type=ScriptType.FOLLOW_UP,
        vertical=None,
        role=None,
        content="""Oi, {contact_name}! {agent_name} aqui.

Liguei ontem e deixei recado na secretária. Queria garantir que chegou até você.

Basicamente: ajudamos {company_vertical} como a {company_name} a [VALUE_PROP].

Tem 1 min?""",
        variables=[
            ScriptVariable.CONTACT_NAME, ScriptVariable.AGENT_NAME,
            ScriptVariable.COMPANY_NAME, ScriptVariable.COMPANY_VERTICAL,
            ScriptVariable.VALUE_PROP
        ]
    ),
    Script(
        id=10,
        name="Email - Primeiro contato",
        type=ScriptType.EMAIL,
        vertical=None,
        role=None,
        content="""Assunto: {company_name} + [VALUE_PROP_CURTO] 🎯

Oi, {contact_name}!

Vi que a {company_name} é destaque em {company_vertical} aqui em {company_city} e queria compartilhar algo rápido.

Ajudamos empresas do seu segmento a [VALUE_PROP_COMPLETO].

Recentemente, ajudamos a [EMPRESA_SIMILAR] a [RESULTADO_QUANTIFICADO].

Se fizer sentido, topo agendar 15 min essa semana? Tenho horários [DIAS_DISPONIVEIS].

Abs,
{agent_name}
[SUA_EMPRESA]
[SEU_LINKEDIN]
[SEU_WHATSAPP]""",
        variables=[
            ScriptVariable.CONTACT_NAME, ScriptVariable.COMPANY_NAME,
            ScriptVariable.COMPANY_VERTICAL, ScriptVariable.COMPANY_CITY,
            ScriptVariable.VALUE_PROP, ScriptVariable.AGENT_NAME
        ]
    ),
    Script(
        id=11,
        name="WhatsApp - Primeiro contato",
        type=ScriptType.WHATSAPP,
        vertical=None,
        role=None,
        content="""Oi, {contact_name}! 👋

Aqui é o {agent_name} da [SUA EMPRESA].

Vi que a {company_name} manda muito bem em {company_vertical} 🚀

A gente ajuda empresas como a sua a [VALUE_PROP_CURTO].

Faz sentido trocar uma ideia rápida? Tenho 15 min [DIAS_DISPONIVEIS] se funcionar pra você.

Abs!""",
        variables=[
            ScriptVariable.CONTACT_NAME, ScriptVariable.AGENT_NAME,
            ScriptVariable.COMPANY_NAME, ScriptVariable.COMPANY_VERTICAL,
            ScriptVariable.VALUE_PROP
        ]
    ),
]


class ScriptManager:
    """Manages call scripts and variable substitution."""

    def __init__(self, db):
        self.db = db
        self._scripts_cache: Dict[str, List[Script]] = {}

    def get_script_for_lead(self, lead: Lead, decision_maker: DecisionMaker = None) -> str:
        """Get the best script for a lead."""
        scripts = self._get_active_scripts(ScriptType.COLD_CALL)

        # Score scripts by relevance
        best_script = None
        best_score = -1

        for script in scripts:
            score = self._score_script_relevance(script, lead, decision_maker)
            if score > best_score:
                best_score = score
                best_script = script

        if not best_script:
            return self._get_default_script()

        return self._render_script(best_script, lead, decision_maker)

    def get_script(self, script_type: ScriptType, lead: Lead, decision_maker: DecisionMaker = None) -> str:
        """Get script of specific type for lead."""
        scripts = self._get_active_scripts(script_type)

        best_script = None
        best_score = -1

        for script in scripts:
            score = self._score_script_relevance(script, lead, decision_maker)
            if score > best_score:
                best_score = score
                best_script = script

        if not best_script:
            return self._get_default_script(script_type)

        return self._render_script(best_script, lead, decision_maker)

    def _get_active_scripts(self, script_type: ScriptType) -> List[Script]:
        """Get active scripts of type (with caching)."""
        cache_key = script_type.value
        if cache_key not in self._scripts_cache:
            # In production, load from database
            # For now, use defaults
            self._scripts_cache[cache_key] = [
                s for s in DEFAULT_SCRIPTS
                if s.type == script_type and s.is_active
            ]
        return self._scripts_cache[cache_key]

    def _score_script_relevance(self, script: Script, lead: Lead, decision_maker: DecisionMaker = None) -> int:
        """Score script relevance (higher = more relevant)."""
        score = 0

        # Vertical match
        if script.vertical and lead.business:
            if script.vertical == lead.business.vertical:
                score += 50
            elif script.vertical is None:
                score += 10  # Universal script

        # Role match
        if script.role and decision_maker:
            if script.role == decision_maker.role:
                score += 30
            elif script.role is None:
                score += 5

        # Prefer specific over universal
        if script.vertical and script.role:
            score += 20

        return score

    def _render_script(self, script: Script, lead: Lead, decision_maker: DecisionMaker = None) -> str:
        """Render script template with lead data."""
        variables = self._build_variables(lead, decision_maker)

        content = script.content
        for var, value in variables.items():
            placeholder = "{" + var + "}"
            content = content.replace(placeholder, value or f"[{var}]")

        return content

    def _build_variables(self, lead: Lead, decision_maker: DecisionMaker = None) -> Dict[str, str]:
        """Build variable dictionary for template substitution."""
        business = lead.business

        # Get decision maker if not provided
        if not decision_maker:
            decision_maker = lead.primary_decision_maker

        variables = {
            "agent_name": "Seu Nome",  # TODO: Get from context
            "contact_name": decision_maker.first_name if decision_maker else "lá",
            "contact_role": decision_maker.role_display if decision_maker else "responsável",
            "company_name": business.display_name if business else "sua empresa",
            "company_vertical": business.vertical if business else "seu segmento",
            "company_city": business.address_city if business else "sua cidade",
            "value_prop": "[SEU VALUE PROP AQUI]",
            "value_prop_curto": "[VALUE PROP CURTO]",
            "value_prop_completo": "[VALUE PROP COMPLETO]",
            "callback_time": "amanhã pela manhã",
            "contact_whatsapp": decision_maker.best_phone if decision_maker else "",
        }

        return variables

    def _get_default_script(self, script_type: ScriptType = ScriptType.COLD_CALL) -> str:
        """Fallback default script."""
        defaults = {
            ScriptType.COLD_CALL: "Olá! Me chamo {agent_name} da [EMPRESA]. Vi que a {company_name} atua em {company_vertical} e queria conversar sobre [VALUE_PROP]. Tem 2 min?",
            ScriptType.VOICEMAIL: "Oi {contact_name}, {agent_name} aqui da [EMPRESA]. Liguei sobre [VALUE_PROP]. Me chama no WhatsApp [SEU_WHATSAPP] quando puder. Obrigado!",
            ScriptType.GATEKEEPER: "Bom dia, {agent_name} da [EMPRESA]. Gostaria de falar com {contact_name} sobre assunto estratégico. Pode transferir?",
            ScriptType.OBJECTION_HANDLING: "Entendo. Só 30 segundos: [VALUE_PROP]. Faz sentido agendar 15 min?",
            ScriptType.FOLLOW_UP: "Oi {contact_name}, {agent_name} aqui. Liguei antes sobre [VALUE_PROP]. Tem 1 min?",
            ScriptType.EMAIL: "Assunto: {company_name} + [VALUE_PROP]\n\nOi {contact_name},\n\nVi a {company_name} e achei relevante [VALUE_PROP].\n\nTopa 15 min?\n\nAbs,\n{agent_name}",
            ScriptType.WHATSAPP: "Oi {contact_name}! {agent_name} da [EMPRESA] 👋\n\nVi a {company_name} em {company_vertical} e a gente ajuda com [VALUE_PROP].\n\nFaz sentido conversar?",
        }
        return defaults.get(script_type, defaults[ScriptType.COLD_CALL])

    def create_custom_script(self, name: str, script_type: ScriptType, content: str,
                            vertical: str = None, role: DecisionMakerRole = None) -> Script:
        """Create a custom script (save to database in production)."""
        # Extract variables from content
        import re
        variables = []
        for match in re.finditer(r"\{(\w+)\}", content):
            var_name = match.group(1)
            try:
                variables.append(ScriptVariable(var_name))
            except ValueError:
                pass  # Unknown variable

        script = Script(
            id=0,  # Will be assigned by DB
            name=name,
            type=script_type,
            vertical=vertical,
            role=role,
            content=content,
            variables=variables,
            is_active=True,
            version="1.0"
        )

        # TODO: Save to database
        # self.db.add(script)

        return script