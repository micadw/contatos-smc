"""Verifica se os contatos de data/contatos.json ainda batem com as páginas oficiais.

Para cada página-fonte: baixa, extrai o texto, salva um retrato em fontes/ (o git
mostra o que mudou) e confere, registro a registro, se o nome do titular, o e-mail
e o telefone ainda aparecem na fonte. O resultado vai para data/status.json, que a
página lê para marcar "ok" ou "revisar". Se algo precisar de revisão, abre (ou
atualiza) uma issue no repositório.

Uso: python scripts/verificar_fontes.py
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

import requests
from bs4 import BeautifulSoup

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "data" / "contatos.json"
STATUS = RAIZ / "data" / "status.json"
FONTES = RAIZ / "fontes"
UA = "Mozilla/5.0 (verificador contatos-smc; github.com/micadw/contatos-smc)"


def normalizar(txt: str) -> str:
    txt = unicodedata.normalize("NFD", txt)
    txt = "".join(c for c in txt if unicodedata.category(c) != "Mn").lower()
    txt = re.sub(r"(?<=\d)[\s.\-]+(?=\d)", "", txt)  # 3397-0056 -> 33970056
    return re.sub(r"\s+", " ", txt).strip()


def slug(url: str) -> str:
    s = re.sub(r"^https?://(www\.)?prefeitura\.sp\.gov\.br/", "", url)
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:90]


def baixar(url: str) -> str | None:
    for tentativa in range(3):
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=40)
            if r.status_code == 200 and len(r.text) > 500:
                sopa = BeautifulSoup(r.text, "html.parser")
                for tag in sopa(["script", "style", "noscript", "header", "footer", "nav"]):
                    tag.decompose()
                return sopa.get_text(" ")
        except requests.RequestException:
            pass
        time.sleep(5 * (tentativa + 1))
    return None


def nome_presente(nome: str, texto: str) -> bool:
    nome = re.sub(r"\(.*?\)", "", nome)
    partes = [p for p in normalizar(nome).split() if len(p) > 2 and p not in {"dos", "das", "de", "da", "do"}]
    if not partes:
        return True
    return partes[0] in texto and partes[-1] in texto


def conferir(reg: dict, textos: dict[str, str | None]) -> dict:
    disponiveis = [textos[u] for u in reg["fontes"] if textos.get(u)]
    if not disponiveis:
        return {"status": "fonte indisponível", "faltando": []}
    texto = " ".join(disponiveis)
    faltando = []
    nomes = reg.get("checar_nomes") or ([] if reg.get("titular") in ("", "ver página") else [reg["titular"]])
    if nomes and not any(nome_presente(n, texto) for n in nomes):
        faltando.append("titular")
    if reg.get("email") and normalizar(reg["email"]) not in texto:
        faltando.append("e-mail")
    tel = re.sub(r"\D", "", reg.get("tel", ""))[:8]
    if tel and tel not in texto:
        faltando.append("telefone")
    return {"status": "revisar" if faltando else "ok", "faltando": faltando}


def abrir_issue(pendencias: list[str], mudaram: list[str], hoje: str) -> None:
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        return
    api = f"https://api.github.com/repos/{repo}/issues"
    cab = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    corpo = [f"Verificação de {hoje}.", ""]
    if pendencias:
        corpo += ["### Registros a revisar", *[f"- {p}" for p in pendencias], ""]
    if mudaram:
        corpo += ["### Páginas-fonte que mudaram desde a última verificação", *[f"- {u}" for u in mudaram], "",
                  "O que mudou aparece no diff do commit desta verificação, na pasta `fontes/`."]
    abertas = requests.get(api, headers=cab, params={"state": "open", "labels": "verificacao"}, timeout=30).json()
    if isinstance(abertas, list) and abertas:
        requests.post(f"{api}/{abertas[0]['number']}/comments", headers=cab, json={"body": "\n".join(corpo)}, timeout=30)
    else:
        requests.post(api, headers=cab, timeout=30, json={
            "title": f"Contatos a revisar ({hoje})", "body": "\n".join(corpo), "labels": ["verificacao"]})


def main() -> int:
    dados = json.loads(DADOS.read_text(encoding="utf-8"))
    registros = dados["smc"] + dados["matarazzo"]
    urls = sorted({u for r in registros for u in r["fontes"]})
    anterior = json.loads(STATUS.read_text(encoding="utf-8")) if STATUS.exists() else {}
    FONTES.mkdir(exist_ok=True)

    textos, fontes_status, mudaram = {}, {}, []
    for url in urls:
        bruto = baixar(url)
        textos[url] = normalizar(bruto) if bruto else None
        if bruto:
            limpo = re.sub(r"[ \t]+", " ", bruto)
            limpo = "\n".join(l.strip() for l in limpo.splitlines() if l.strip())
            (FONTES / f"{slug(url)}.txt").write_text(limpo + "\n", encoding="utf-8")
            h = hashlib.sha256(limpo.encode()).hexdigest()[:16]
            antes = anterior.get("fontes", {}).get(url, {}).get("hash")
            if antes and antes != h:
                mudaram.append(url)
            fontes_status[url] = {"ok": True, "hash": h, "mudou": bool(antes and antes != h)}
        else:
            fontes_status[url] = {"ok": False, "hash": anterior.get("fontes", {}).get(url, {}).get("hash")}
        time.sleep(2)

    res, pendencias = {}, []
    for reg in registros:
        res[reg["id"]] = conferir(reg, textos)
        if res[reg["id"]]["status"] != "ok":
            pendencias.append(f"**{reg['sigla']}** ({reg['titular']}): {res[reg['id']]['status']}"
                              + (f" — não encontrado: {', '.join(res[reg['id']]['faltando'])}" if res[reg["id"]]["faltando"] else ""))

    hoje = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).strftime("%Y-%m-%d %H:%M")
    STATUS.write_text(json.dumps({"verificado_em": hoje, "fontes": fontes_status, "registros": res},
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(urls)} fontes, {len(pendencias)} registros a revisar, {len(mudaram)} fontes mudaram")
    if pendencias or mudaram:
        abrir_issue(pendencias, mudaram, hoje)
    return 0


if __name__ == "__main__":
    sys.exit(main())
