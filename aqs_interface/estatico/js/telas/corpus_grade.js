import { h, trocar } from "../dom.js";
import { botao } from "../partes/acao.js";
import { frasearProblema } from "../partes/recado.js";

const COLUNA_DO_ARQUIVO = "file";
const PRIMEIRA_LINHA = 2;
const MAIOR_LARGURA = 34;

/** Junta o metadata.csv aos documentos: uma linha por documento e, no fim, as que sobraram. */
export function lerTabela({ documentos, metadata }) {
  const posicao = Math.max(0, metadata.colunas.findIndex((c) => c.toLowerCase() === COLUNA_DO_ARQUIVO));
  const nomeDaColuna = metadata.colunas[posicao] ?? COLUNA_DO_ARQUIVO;
  const colunas = metadata.colunas.filter((_, i) => i !== posicao);
  const linhas = metadata.linhas.map((celulas, i) => ({
    arquivo: celulas[posicao], valores: celulas.filter((_, c) => c !== posicao), gravada: true, numero: i + PRIMEIRA_LINHA,
  }));
  const comLinha = new Map(linhas.map((l) => [l.arquivo.normalize("NFC"), l]));
  const nomes = new Set(documentos.map((d) => d.nome.normalize("NFC")));
  return {
    posicao, nomeDaColuna, colunas,
    linhas: [
      ...documentos.map((d) => comLinha.get(d.nome.normalize("NFC")) ?? { arquivo: d.nome, valores: colunas.map(() => ""), gravada: false }),
      ...linhas.filter((l) => !nomes.has(l.arquivo.normalize("NFC")) || comLinha.get(l.arquivo.normalize("NFC")) !== l).map((l) => ({ ...l, sobra: true })),
    ],
  };
}

/** O que vai no PUT, com a linha da tela de cada linha enviada. Documento que nunca teve variável não ganha linha. */
export function montarPedido({ posicao, nomeDaColuna, colunas, linhas }) {
  const comArquivo = (celulas, arquivo) => [...celulas.slice(0, posicao), arquivo, ...celulas.slice(posicao)];
  const enviadas = linhas.filter((l) => l.gravada || l.valores.some((v) => v.trim()));
  return { enviadas, corpo: { colunas: comArquivo(colunas, nomeDaColuna), linhas: enviadas.map((l) => comArquivo(l.valores, l.arquivo)) } };
}

/** Grade editável das variáveis. `tabela` é mudada no lugar e `aoMudar()` avisa. */
export function gradeDeVariaveis(tabela, { aoMudar, avisar }) {
  const elemento = h("div", { class: "tabela-rolo alta grade", tabindex: "-1" });
  let editando = null;
  let problemas = new Map();
  const acharCelula = (l, c) => elemento.querySelector(`input[data-l="${l}"][data-c="${c}"]`);

  function desenhar() {
    const { colunas, linhas } = tabela;
    trocar(elemento, h("table", null, h("caption", { class: "so-leitor" }, "Variáveis por documento"),
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "documento"), colunas.map((nome, c) => h("th", { scope: "col", variaveis: { "--letras": Math.min(MAIOR_LARGURA, Math.max(...linhas.map((l) => (l.valores[c] ?? "").length), 0)) } }, editando === c ? editarColuna(nome, c) : verColuna(nome, c))),
        h("th", { class: "resto" }, h("span", { class: "so-leitor" }, "Ações")))),
      h("tbody", null, linhas.map((linha, l) => {
        const meus = problemas.get(linha) ?? [];
        return [h("tr", { class: [linha.sobra && "sobra", meus.length > 0 && "com-problema"] },
          h("th", { scope: "row" }, linha.arquivo),
          colunas.map((nome, c) => h("td", null, h("input", {
            type: "text", value: linha.valores[c] ?? "", dados: { l, c }, "aria-label": `${nome} de ${linha.arquivo}`, autocomplete: "off", spellcheck: "false",
            oninput: (evento) => { linha.valores[c] = evento.target.value; aoMudar(); },
          }))),
          h("td", { class: "resto" }, linha.sobra && botao("Tirar a linha", { tipo: "discreto pequeno", "aria-label": `Tirar a linha de ${linha.arquivo}`, aoClicar: () => { linhas.splice(l, 1); aoMudar(); desenhar(); } }))),
        (linha.sobra || meus.length > 0) && h("tr", { class: "nota-da-linha" }, h("td", { colspan: colunas.length + 2 },
          meus.length ? h("p", { class: "erro-da-acao" }, meus.map(frasearProblema).join(" ")) : h("p", { class: "ajuda" }, "Este documento não está na pasta do corpus.")))];
      }))));
  }

  function verColuna(nome, c) {
    return h("button", { type: "button", class: "ordenar", "aria-label": `Mudar a coluna ${nome}`, onclick: () => abrirColuna(c) }, nome || "sem nome");
  }

  function editarColuna(nome, c) {
    const campo = h("input", { type: "text", value: nome, "aria-label": "Nome da coluna", autocomplete: "off", spellcheck: "false" });
    const fechar = (gravar) => {
      const novo = campo.value.trim();
      if (gravar && novo !== nome) {
        const razao = conferirNome(novo, c);
        if (razao) { avisar(razao); campo.focus(); return; }
        tabela.colunas[c] = novo;
        aoMudar();
      }
      editando = null;
      desenhar();
      elemento.querySelectorAll("thead .ordenar")[c]?.focus();
    };
    campo.addEventListener("keydown", (evento) => {
      if (evento.key === "Enter") fechar(true);
      if (evento.key === "Escape") fechar(false);
    });
    return h("div", { class: "coluna-aberta" }, campo, h("div", null, botao("Renomear", { tipo: "discreto pequeno", aoClicar: () => { fechar(true); } }),
      botao("Tirar", { tipo: "discreto pequeno", "aria-label": `Tirar a coluna ${nome}`, aoClicar: () => { tirarColuna(c); } })));
  }

  function abrirColuna(c) {
    editando = c;
    desenhar();
    const campo = elemento.querySelector(".coluna-aberta input");
    campo.focus();
    campo.select();
  }

  function tirarColuna(c) {
    tabela.colunas.splice(c, 1);
    for (const linha of tabela.linhas) linha.valores.splice(c, 1);
    editando = null;
    aoMudar();
    desenhar();
  }

  /** Por que o nome não serve, ou "". */
  function conferirNome(nome, c = -1) {
    if (!nome) return "Escreva o nome da variável.";
    const usado = [tabela.nomeDaColuna, ...tabela.colunas.filter((_, i) => i !== c)].some((n) => n.toLowerCase() === nome.toLowerCase());
    return usado ? `Já existe a coluna ${nome}.` : "";
  }

  elemento.addEventListener("keydown", (evento) => {
    const campo = evento.target;
    if (!campo.dataset.l) return;
    const [l, c] = [Number(campo.dataset.l), Number(campo.dataset.c)];
    const [inicio, fim] = [campo.selectionStart, campo.selectionEnd];
    const naPonta = { ArrowLeft: inicio === 0 && fim === 0, ArrowRight: inicio === campo.value.length && fim === inicio };
    const destino = {
      Enter: [l + (evento.shiftKey ? -1 : 1), c], ArrowDown: [l + 1, c], ArrowUp: [l - 1, c],
      ArrowLeft: naPonta.ArrowLeft && [l, c - 1], ArrowRight: naPonta.ArrowRight && [l, c + 1],
    }[evento.key];
    if (!destino) return;
    const vizinha = acharCelula(...destino);
    if (evento.key !== "ArrowLeft" && evento.key !== "ArrowRight") evento.preventDefault();
    if (!vizinha) return;
    evento.preventDefault();
    vizinha.focus();
    vizinha.select();
  });

  elemento.addEventListener("paste", (evento) => {
    const campo = evento.target;
    const texto = evento.clipboardData.getData("text/plain").replace(/\r\n?/g, "\n").replace(/\n$/, "");
    if (!campo.dataset.l || !/[\t\n]/.test(texto)) return;
    evento.preventDefault();
    const [l, c] = [Number(campo.dataset.l), Number(campo.dataset.c)];
    const bloco = texto.split("\n").map((linha) => linha.split("\t"));
    let sobrou = false;
    bloco.forEach((celulas, i) => celulas.forEach((valor, j) => {
      const linha = tabela.linhas[l + i];
      if (!linha || c + j >= tabela.colunas.length) { sobrou = true; return; }
      linha.valores[c + j] = valor.trim();
    }));
    aoMudar();
    desenhar();
    acharCelula(l, c)?.focus();
    if (sobrou) avisar("Parte do bloco não coube na tabela e ficou de fora. Confira as colunas e as linhas.");
  });

  desenhar();
  return {
    elemento, desenhar, conferirNome,
    acrescentar(nome) {
      tabela.colunas.push(nome);
      for (const linha of tabela.linhas) linha.valores.push("");
      aoMudar();
      desenhar();
      acharCelula(0, tabela.colunas.length - 1)?.focus();
    },
    /** Mostra cada problema embaixo da linha dele. */
    marcar(porLinha) { problemas = porLinha; desenhar(); },
  };
}
