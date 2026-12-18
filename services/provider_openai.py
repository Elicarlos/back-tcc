"""Chamada à API da OpenAI (SDK oficial, Responses API).

Os modelos atuais recusam temperature/top_p. `store=False` pede que a resposta não fique guardada
para consulta posterior. Os logs nunca incluem o texto do aluno.
"""
import base64
from typing import Optional

from services.chave_pool import ErroDeChave

TIPOS_DE_IMAGEM = {"image/jpeg", "image/png", "image/webp", "image/gif"}
# Inclui os tokens de raciocínio.
MAX_TOKENS = 16000
TEMPO_LIMITE = 40.0


async def chamar(
    prompt: str,
    *,
    chave: str,
    modelo: str,
    esforco: str,
    image_bytes: Optional[bytes] = None,
    mime_type: Optional[str] = None,
) -> Optional[str]:
    import openai  # importado aqui: quem usa outro provedor não precisa do pacote

    conteudo = [{"type": "input_text", "text": prompt}]
    if image_bytes:
        if mime_type not in TIPOS_DE_IMAGEM:
            print(f"[AVISO] OpenAI não lê imagens do tipo {mime_type}.")
            return None
        dados = base64.standard_b64encode(image_bytes).decode("ascii")
        conteudo.append({"type": "input_image", "image_url": f"data:{mime_type};base64,{dados}"})

    try:
        async with openai.AsyncOpenAI(api_key=chave, timeout=TEMPO_LIMITE, max_retries=2) as cliente:
            resposta = await cliente.responses.create(
                model=modelo,
                input=[{"role": "user", "content": conteudo}],
                reasoning={"effort": esforco},
                max_output_tokens=MAX_TOKENS,
                store=False,
            )
    except openai.APIStatusError as erro:
        print(f"[ERRO] OpenAI respondeu {erro.status_code} ({type(erro).__name__}) com o modelo {modelo}.")
        if erro.status_code in (401, 403, 429):
            raise ErroDeChave(permanente=erro.status_code in (401, 403)) from erro
        return None
    except openai.APIConnectionError as erro:
        print(f"[ERRO] Sem conexão com a API da OpenAI ({type(erro).__name__}).")
        return None

    if resposta.status != "completed":
        print(f"[AVISO] OpenAI não completou a resposta: {resposta.status}.")
        return None

    uso = resposta.usage
    print(f"[TOKENS] openai {modelo}: entrada={uso.input_tokens} saída={uso.output_tokens} total={uso.total_tokens}")
    from services.uso_tokens import registrar as registrar_uso_tokens
    registrar_uso_tokens("openai", modelo, uso.input_tokens, uso.output_tokens)

    texto = (resposta.output_text or "").strip()
    return texto or None
