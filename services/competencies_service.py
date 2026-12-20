from typing import Dict, List, Optional
from core.config import settings
from services.avaliacao import AnaliseIndisponivel, competencia_valida, competencia_v_valida, pedir_avaliacao

async def analisar_competencia_1(texto: str, erros_languagetool: List[Dict]) -> Dict:
    """
    Analisa a Competência I: Domínio da modalidade escrita formal da Língua Portuguesa.
    Analisa estrutura sintática e desvios gramaticais/ortográficos.
    Nota máxima (200): Estrutura sintática excelente (máx 1 falha) e no máximo 2 desvios.
    """
    if not settings.IA_DISPONIVEL:
        raise AnaliseIndisponivel("Competência I")

    resumo_erros = "\n".join([f"- Erro: {err.get('message')} (Contexto: '{texto[err.get('offset'):err.get('offset')+err.get('length')]}')" for err in erros_languagetool[:15]])

    prompt = f"""Você é um corretor oficial do ENEM. Analise a Competência I do texto abaixo.
    
    Texto da Redação:
    "{texto}"

    Erros gramaticais preliminares detectados pelo sistema:
    {resumo_erros}

    Instruções de Avaliação da Competência I:
    1. Estrutura sintática: Analise como o participante constrói suas orações/períodos. Identifique falhas como truncamento (pontuar orações que deviam estar no mesmo período), justaposição (emendar orações sem pontuação) ou excesso/falta de palavras. Classifique como excelente, boa, regular ou deficiente.
    2. Desvios: Erros de convenção da escrita (ortografia, acentuação, hífen, maiúsculas/minúsculas), desvios gramaticais (concordância, regência, pontuação, crase, paralelismo), escolha de registro (marcas de oralidade/informalidade) e escolha de vocabulário (palavras imprecisas).
    3. Critério para Nota Máxima (200): Estrutura sintática excelente (no máximo uma falha de estrutura sintática) E no máximo 2 desvios gramaticais/ortográficos de natureza leve.
    4. Atribua uma das notas possíveis da grade do ENEM: 0, 40, 80, 120, 160 ou 200.
    5. trechos_marcados: cite até 3 trechos (CÓPIA EXATA, caractere por caractere, do texto acima) que mais pesaram contra a nota, cada um com um comentário curto do que há de errado nele. Se a nota for 200, pode ser uma lista vazia.

    Responda APENAS com um objeto JSON no seguinte formato:
    {{
        "nota": 160,
        "justificativa": "Justificativa clara detalhando as falhas de estrutura e os desvios encontrados no texto.",
        "detalhes": {{
            "estrutura_sintatica_nivel": "excelente" | "boa" | "regular" | "deficiente",
            "falhas_sintaticas": ["exemplo de truncamento ou justaposição no texto"],
            "desvios": ["exemplo de desvio encontrado no texto"],
            "trechos_marcados": [
                {{"trecho": "cópia exata de um trecho do texto", "comentario": "o que está errado nesse trecho"}}
            ]
        }}
    }}
    """

    return await pedir_avaliacao("Competência I", prompt, competencia_valida)


async def analisar_competencia_2(texto: str, tema: Optional[str] = None) -> Dict:
    """
    Analisa a Competência II: Compreensão do tema, tipologia textual e repertório sociocultural.
    - Abordagem do Tema: discussão completa de todos os elementos da frase temática vs tangenciamento.
    - Tipologia Textual: dissertativo-argumentativo em prosa, presença de partes embrionárias, traços constantes de narração.
    - Repertório Sociocultural: legitimado (áreas do conhecimento científico/cultural e que extrapola textos motivadores), pertinente e de uso produtivo.
    """
    if not settings.IA_DISPONIVEL:
        raise AnaliseIndisponivel("Competência II")

    contexto_tema = f"Tema da Proposta: \"{tema}\"" if tema else "Tema não especificado."

    prompt = f"""Você é um corretor oficial do ENEM. Analise a Competência II do texto abaixo.
    
    {contexto_tema}
    
    Texto da Redação:
    "{texto}"

    Instruções de Avaliação da Competência II:
    1. Abordagem do Tema: Verifique se todos os elementos da frase temática foram discutidos ou se houve tangenciamento (quando fala do assunto geral, mas esquece partes centrais).
    2. Tipologia Textual: Verifique se o texto é dissertativo-argumentativo em prosa, contendo introdução, desenvolvimento/argumentação e conclusão com proporções adequadas. Partes muito curtas são chamadas de "embrionárias" e penalizadas. Traços de narração constantes impedem notas altas.
    3. Repertório Sociocultural: Verifique informações externas (citações, dados históricos, livros, filmes, filosofia, etc.) trazidas. A nota alta exige que o repertório seja LEGITIMADO (respaldado em áreas do conhecimento científico/cultural e que extrapola os textos motivadores), PERTINENTE (relacionado ao tema) e com USO PRODUTIVO (vinculado à argumentação do participante).
    4. Atribua uma das notas possíveis da grade do ENEM: 0, 40, 80, 120, 160 ou 200.
    5. trechos_marcados: cite até 3 trechos (CÓPIA EXATA, caractere por caractere, do texto acima) que mais pesaram contra a nota (tangenciamento, parte embrionária, repertório fraco etc.), cada um com um comentário curto. Se a nota for 200, pode ser uma lista vazia.

    Responda APENAS com um objeto JSON no seguinte formato:
    {{
        "nota": 160,
        "justificativa": "Justificativa clara explicando a abordagem temática, a estrutura do texto dissertativo e a legitimação/produtividade do repertório utilizado.",
        "detalhes": {{
            "abordagem_tema": "completa" | "tangencial" | "nula",
            "tipologia_textual": "adequada" | "inadequada" | "presenca_narracao",
            "repertorios_socioculturais": [
                {{
                    "repertorio": "Citação/filme/dado citado",
                    "legitimado": true | false,
                    "pertinente": true | false,
                    "produtivo": true | false,
                    "explicacao": "Breve explicação sobre a pertinência e produtividade deste repertório."
                }}
            ],
            "trechos_marcados": [
                {{"trecho": "cópia exata de um trecho do texto", "comentario": "o que está errado nesse trecho"}}
            ]
        }}
    }}
    """

    return await pedir_avaliacao("Competência II", prompt, competencia_valida)


async def analisar_competencia_3(texto: str, tema: Optional[str] = None) -> Dict:
    """
    Analisa a Competência III: Seleção, relação, organização e interpretação de informações (coerência).
    - Projeto de texto: planejamento prévio visível, tese clara na introdução desenvolvida ao longo do texto.
    - Desenvolvimento: fundamentação de fatos/opiniões de forma clara, sem deixar relações implícitas.
    """
    if not settings.IA_DISPONIVEL:
        raise AnaliseIndisponivel("Competência III")

    contexto_tema = f"Tema da Proposta: \"{tema}\"" if tema else "Tema não especificado."

    prompt = f"""Você é um corretor oficial do ENEM. Analise a Competência III do texto abaixo.
    
    {contexto_tema}
    
    Texto da Redação:
    "{texto}"

    Instruções de Avaliação da Competência III:
    1. Projeto de texto: É o planejamento prévio que se percebe lendo a redação. Verifique se o texto tem uma direção clara, se os argumentos foram bem selecionados, hierarquizados estrategicamente e se cumprem o que foi prometido na introdução (tese).
    2. Desenvolvimento: Avalie o desdobramento e fundamentação das ideias e opiniões. Um bom desenvolvimento explica as ideias claramente, não deixando para o leitor a tarefa de adivinhar a relação entre os argumentos e o ponto de vista (evitando lacunas argumentativas).
    3. Regra de Nota Zero: A nota será zero caso o texto seja considerado apenas um aglomerado de palavras sem direção e que tangencia o tema.
    4. Atribua uma das notas possíveis da grade do ENEM: 0, 40, 80, 120, 160 ou 200.
    5. trechos_marcados: cite até 3 trechos (CÓPIA EXATA, caractere por caractere, do texto acima) com lacunas argumentativas ou falhas no projeto de texto, cada um com um comentário curto. Se a nota for 200, pode ser uma lista vazia.

    Responda APENAS com um objeto JSON no seguinte formato:
    {{
        "nota": 160,
        "justificativa": "Justificativa clara baseada no projeto de texto estratégico e no aprofundamento ou lacunas do desenvolvimento dos argumentos.",
        "detalhes": {{
            "projeto_texto": "estrategico" | "com_falhas" | "inexistente",
            "desenvolvimento": "excelente" | "bom" | "regular" | "lacunar",
            "trechos_marcados": [
                {{"trecho": "cópia exata de um trecho do texto", "comentario": "o que está errado nesse trecho"}}
            ]
        }}
    }}
    """

    return await pedir_avaliacao("Competência III", prompt, competencia_valida)


async def analisar_competencia_4(texto: str) -> Dict:
    """
    Analisa a Competência IV: Conhecimento dos mecanismos linguísticos de argumentação (coesão).
    - Recursos coesivos: presença constante de operadores argumentativos interparágrafos (entre parágrafos) e intraparágrafos (dentro dos parágrafos).
    - Repetições e Inadequações: penaliza repetições excessivas de conectivos e usos inadequados (que alteram o sentido pretendido).
    - Monobloco: texto sem parágrafos (máximo nota baixa).
    """
    if not settings.IA_DISPONIVEL:
        raise AnaliseIndisponivel("Competência IV")

    prompt = f"""Você é um corretor oficial do ENEM. Analise a Competência IV do texto abaixo.
    
    Texto da Redação:
    "{texto}"

    Instruções de Avaliação da Competência IV:
    1. Recursos coesivos: Presença constante de operadores argumentativos (conjunções, pronomes, preposições) tanto dentro dos parágrafos (intraparágrafos) quanto entre os parágrafos (interparágrafos).
    2. Repetições e Inadequações: Verifique se há repetições excessivas de conectivos próximos uns dos outros ou uso inadequado deles (ex: usar "portanto" em uma relação que exigiria "porém").
    3. Monobloco: Classifique se o texto foi escrito sem separação de parágrafos. Redações escritas em formato monobloco têm penalidade severa (não passam de nota baixa).
    4. Atribua uma das notas possíveis da grade do ENEM: 0, 40, 80, 120, 160 ou 200.
    5. trechos_marcados: cite até 3 trechos (CÓPIA EXATA, caractere por caractere, do texto acima) com repetição ou inadequação de conectivos, cada um com um comentário curto. Se a nota for 200, pode ser uma lista vazia.

    Responda APENAS com um objeto JSON no seguinte formato:
    {{
        "nota": 160,
        "justificativa": "Justificativa clara focando na variedade de recursos coesivos inter e intraparágrafos, bem como repetições ou inadequações de conectivos.",
        "detalhes": {{
            "is_monobloco": true | false,
            "coesao_interparagrafos": "excelente" | "boa" | "regular" | "insuficiente",
            "coesao_intraparagrafos": "excelente" | "boa" | "regular" | "insuficiente",
            "repeticoes_excessivas": ["conectivos repetidos desnecessariamente no texto"],
            "inadequacoes": ["conectivos usados de forma inadequada"],
            "trechos_marcados": [
                {{"trecho": "cópia exata de um trecho do texto", "comentario": "o que está errado nesse trecho"}}
            ]
        }}
    }}
    """

    return await pedir_avaliacao("Competência IV", prompt, competencia_valida)


async def analisar_competencia_5(texto: str, tema: Optional[str] = None) -> Dict:
    """
    Analisa a Competência V: Proposta de intervenção e Direitos Humanos.
    - Direitos Humanos: Zera a Competência V se incitar tortura, morte, censura, ou negar direitos fundamentais.
    - 5 Elementos essenciais: Ação (o quê), Agente (quem), Modo/Meio (como), Efeito (para quê), Detalhamento (informação adicional de algum elemento).
    """
    if not settings.IA_DISPONIVEL:
        raise AnaliseIndisponivel("Competência V")

    contexto_tema = f"Tema da Proposta: \"{tema}\"" if tema else "Tema não especificado."

    prompt = f"""Você é um corretor oficial do ENEM. Analise a Competência V do texto abaixo.
    
    {contexto_tema}
    
    Texto da Redação:
    "{texto}"

    Instruções de Avaliação da Competência V:
    1. Regras para Nota Zero (0) na Competência V:
       A nota na Competência V deve ser obrigatoriamente 0 APENAS se:
       - O candidato não apresentar absolutamente nenhuma proposta de intervenção (nenhuma sugestão de ação, medida ou solução, nem mesmo vaga ou implícita).
       - A proposta for copiada integralmente dos textos motivadores.
       - A proposta elaborada não tiver nenhuma relação com o assunto/tema.
       - A intervenção sugerida desrespeitar de forma explícita e deliberada os Direitos Humanos (como incitar violência, tortura, agressão física, censura ou negar direitos fundamentais).
       IMPORTANTE: uma proposta vaga, incompleta, sem agente explícito ou em voz passiva (ex.: "é necessário fazer X", "deveria haver mais fiscalização") NÃO é "nenhuma proposta" — ela existe e deve ser avaliada pela contagem de elementos abaixo, não zerada por estar incompleta. A nota 0 por "ausência de proposta" é para quando o texto genuinamente não sugere nenhuma ação/solução, não para penalizar uma proposta mal formulada ou parcial.
    2. Elementos da proposta (caso não se enquadre em Nota Zero):
       A nota é calculada contando a presença de 5 elementos essenciais na proposta mais completa do texto (cada elemento presente soma 40 pontos, totalizando até 200). Avalie cada elemento de forma independente e com crédito parcial: mesmo sem um agente nomeado, se o texto já indica uma ação concreta (ex.: "o governo" implícito pelo contexto, ou mesmo só a ação em si), conte "Ação" como presente e dê crédito pelos demais elementos que aparecerem, ainda que a proposta como um todo seja simples:
       - Ação: O que deve ser feito na prática.
       - Agente: Quem vai executar a ação (Governo, mídia, escolas, sociedade, etc.).
       - Modo/Meio: Como ou por meio de que a ação será realizada.
       - Efeito: Para quê a ação será feita (consequência ou objetivo).
       - Detalhamento: Informação adicional, justificativa ou especificação a um dos quatro elementos anteriores.
    3. Atribua uma das notas possíveis da grade do ENEM: 0, 40, 80, 120, 160 ou 200 — resultado direto da contagem de elementos presentes (nunca 0 só porque a proposta é incompleta ou informal).
    4. trechos_marcados: cite até 3 trechos (CÓPIA EXATA, caractere por caractere, do texto acima) relevantes pra nota desta competência (elemento ausente, proposta vaga, problema de direitos humanos), cada um com um comentário curto. Se a nota for 200, pode ser uma lista vazia.
    5. IMPORTANTE sobre o campo "justificativa": decida sua análise primeiro e escreva só a conclusão final, pronta pra um aluno ler. NUNCA exponha o processo de raciocínio (proibido escrever algo como "analisando...", "reavaliando os trechos...", "mas estritamente mapeando os 5 elementos..."). A contagem de elementos mencionada na prosa da justificativa tem que ser exatamente igual à contagem marcada em "elementos_presentes" abaixo — nunca afirme um número de elementos no texto e marque uma quantidade diferente como "presente: true" na lista estruturada.

    Responda APENAS com um objeto JSON no seguinte formato:
    {{
        "nota": 160,
        "justificativa": "Justificativa detalhada sobre quais elementos foram encontrados na proposta de intervenção e a confirmação sobre o respeito aos direitos humanos.",
        "detalhes": {{
            "respeita_direitos_humanos": true | false,
            "trechos_marcados": [
                {{"trecho": "cópia exata de um trecho do texto", "comentario": "o que está errado nesse trecho"}}
            ],
            "elementos_presentes": {{
                "acao": {{
                    "presente": true | false,
                    "trecho": "Trecho que descreve a ação ou null"
                }},
                "agente": {{
                    "presente": true | false,
                    "trecho": "Trecho que descreve o agente ou null"
                }},
                "modo_meio": {{
                    "presente": true | false,
                    "trecho": "Trecho que descreve o modo/meio ou null"
                }},
                "efeito": {{
                    "presente": true | false,
                    "trecho": "Trecho que descreve o efeito ou null"
                }},
                "detalhamento": {{
                    "presente": true | false,
                    "trecho": "Trecho que descreve o detalhamento ou null"
                }}
            }}
        }}
    }}
    """

    return await pedir_avaliacao("Competência V", prompt, competencia_v_valida)
