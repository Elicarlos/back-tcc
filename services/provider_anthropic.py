"""Chamada à API da Claude (SDK oficial da Anthropic).

Os modelos atuais recusam temperature/top_p, então o comportamento é guiado só pelo prompt e pelo effort.
Os logs nunca incluem o texto do aluno.
"""
import base64
from typing import Optional

from services.chave_pool import ErroDeChave

TIPOS_DE_IMAGEM = {"image/jpeg", "image/png", "image/webp", "image/gif"}
# O raciocínio do modelo conta no limite: um teto curto cortaria a resposta antes do texto.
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
    import anthropic  # importado aqui: quem usa outro provedor não precisa do pacote

    conteudo = []
    if image_bytes:
        if mime_type not in TIPOS_DE_IMAGEM:
            print(f"[AVISO] Claude não lê imagens do tipo {mime_type}.")
            return None
        conteudo.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": mime_type,
                    "data": base64.standard_b64encode(image_bytes).decode("ascii"),
                },
            }
        )
    conteudo.append({"type": "text", "text": prompt})

    try:
        async with anthropic.AsyncAnthropic(api_key=chave, timeout=TEMPO_LIMITE, max_retries=2) as cliente:
            resposta = await cliente.messages.create(
                model=modelo,
                max_tokens=MAX_TOKENS,
                output_config={"effort": esforco},
                messages=[{"role": "user", "content": conteudo}],
            )
    except anthropic.APIStatusError as erro:
        print(f"[ERRO] Claude respondeu {erro.status_code} ({type(erro).__name__}) com o modelo {modelo}.")
        if erro.status_code in (401, 403, 429):
            # Chave inválida (permanente) ou cota estourada (transitório): quem chamou decide se troca de chave.
            raise ErroDeChave(permanente=erro.status_code in (401, 403)) from erro
        return None
    except anthropic.APIConnectionError as erro:
        print(f"[ERRO] Sem conexão com a API da Claude ({type(erro).__name__}).")
        return None

    if resposta.stop_reason in ("refusal", "max_tokens"):
        print(f"[AVISO] Claude não completou a resposta: {resposta.stop_reason}.")
        return None

    uso = resposta.usage
    print(f"[TOKENS] anthropic {modelo}: entrada={uso.input_tokens} saída={uso.output_tokens}")
    from services.uso_tokens import registrar as registrar_uso_tokens
    registrar_uso_tokens("anthropic", modelo, uso.input_tokens, uso.output_tokens)

    texto = "".join(bloco.text for bloco in resposta.content if bloco.type == "text").strip()
    return texto or None
