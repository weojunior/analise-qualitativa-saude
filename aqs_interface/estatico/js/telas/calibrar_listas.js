import { h, novoId, trocar } from "../dom.js";
import { comparar, plural, simplificar } from "../formato.js";
import { botao } from "../partes/acao.js";

const PASSO = 100;
const TEXTOS = {
  stopwords: {
    explica: "Estas palavras ficam fora da análise. Tirar a forma do dicionário tira também as flexões: perceber leva junto percebeu e percebia.",
    campos: [["palavra", "palavra"]], tirar: "Devolver", nenhuma: "Nenhuma palavra tirada ainda.",
    colar: "Uma palavra por linha.", unidade: ["palavra", "palavras"],
  },
  sinonimos: {
    explica: "A primeira palavra passa a contar como a segunda.",
    campos: [["variante", "palavra"], ["canonico", "forma que fica"]], tirar: "Separar", nenhuma: "Nenhum sinônimo ainda. Una duas formas na tabela ou escreva o par aqui.",
    colar: "Um par por linha, separado por vírgula. Exemplo: remedinho, remédio.", unidade: ["sinônimo", "sinônimos"],
  },
  expressoes: {
    explica: "Cada expressão conta como uma palavra só, como plano de saúde.",
    campos: [["expressao", "expressão"]], tirar: "Desfazer", nenhuma: "Nenhuma expressão ainda. Escreva duas ou mais palavras que andam juntas.",
    colar: "Uma expressão por linha.", unidade: ["expressão", "expressões"],
  },
};

/** Uma lista inteira em linhas editáveis, com acrescentar, tirar, procurar e colar várias. */
export function editorDaLista(lista, { listas, razaoDaTrava }) {
  const textos = TEXTOS[lista];
  const minha = `editor-${lista}`;
  let limite = PASSO;
  const procura = h("input", { type: "search", placeholder: `procurar ${textos.unidade[0]}`, "aria-label": `Procurar ${textos.unidade[0]}`, autocomplete: "off", spellcheck: "false" });
  const salvo = h("p", { class: "ajuda", role: "status" });
  const corpo = h("ul", { class: ["itens", textos.campos.length > 1 && "pares"] });
  const mais = botao(`Mostrar mais ${PASSO}`, { tipo: "discreto pequeno", aoClicar: () => { limite += PASSO; desenhar(); } });
  const novos = textos.campos.map(([, nome]) => campoDeTexto(`Nova ${nome}`, nome));
  const erroDoNovo = erroVazio();
  const acrescentar = botao("Acrescentar", { aoClicar: () => { incluirNovo(); } });
  const colagem = h("textarea", { "aria-label": "Colar várias", spellcheck: "false", rows: 6 });
  const errosDaColagem = h("ul", { class: "problemas erro-da-acao", role: "alert" });
  const colar = botao("Acrescentar todas", { emCurso: "Acrescentando", aoClicar: incluirColadas });
  const blocoDeColar = h("details", { class: "recolhido" }, h("summary", null, "Colar várias"),
    h("div", { class: "campo colagem" }, h("p", { class: "ajuda" }, textos.colar), colagem, errosDaColagem, h("div", { class: "acoes" }, colar)));
  const entrada = h("div", { class: "entrada" }, h("div", { class: "nova-linha" }, novos, acrescentar), erroDoNovo, blocoDeColar);
  const elemento = h("div", { class: "editor-da-lista" }, h("p", null, textos.explica), entrada,
    h("div", { class: "procura" }, procura, salvo), corpo, h("div", { class: "acoes" }, mais));

  procura.addEventListener("input", () => { limite = PASSO; desenhar(); });
  for (const campo of novos) {
    campo.addEventListener("keydown", (evento) => { if (evento.key === "Enter") { evento.preventDefault(); incluirNovo(); } });
  }
  listas.ouvir((qual, origem) => { if (qual === lista && origem !== minha) desenhar(); });

  function desenhar() {
    const { itens, problemas = [], preparada } = listas.ver(lista);
    const nova = (item) => preparada && !item.aplicada;
    const texto = simplificar(procura.value.trim());
    const trava = razaoDaTrava();
    entrada.hidden = Boolean(trava);
    const [primeiro] = textos.campos[0];
    // em ordem alfabética, com as que ainda não valeram na frente
    const vistos = itens.map((item, posicao) => ({ item, posicao }))
      .filter(({ item }) => !texto || simplificar(textos.campos.map(([c]) => item[c]).join(" ")).includes(texto))
      .sort((a, b) => nova(b.item) - nova(a.item) || comparar(a.item[primeiro], b.item[primeiro]));
    trocar(corpo, vistos.slice(0, limite).map(({ item, posicao }) => montarLinha(item, posicao, problemas.filter((p) => p.linha && p.linha === item.linha), trava, nova(item))));
    if (!vistos.length) trocar(corpo, h("li", { class: "vazio" }, itens.length ? "Nada com esse texto." : textos.nenhuma));
    mais.hidden = vistos.length <= limite;
    salvo.textContent = texto ? plural(vistos.length, ...textos.unidade) : "";
  }

  function montarLinha(item, posicao, problemas, trava, nova) {
    const erro = erroVazio();
    if (problemas.length) acusar(erro, problemas.map((p) => p.mensagem).join(" "));
    let gravado = item;
    const campos = textos.campos.map(([nome, rotulo]) => {
      const campo = campoDeTexto(rotulo, rotulo, item[nome]);
      campo.readOnly = Boolean(trava);
      campo.addEventListener("keydown", (evento) => { if (evento.key === "Enter") campo.blur(); });
      campo.addEventListener("change", () => gravar());
      return campo;
    });
    async function gravar() {
      const novo = { ...lerCampos(campos), ...(lista === "expressoes" ? { forma: "" } : {}) };
      acusar(erro, "");
      try {
        await listas.mudar(lista, (atuais) => atuais.map((i, n) => (n === posicao ? novo : i)), minha);
        gravado = novo;
        salvo.textContent = "salvo";
      } catch (falha) {
        acusar(erro, frase(falha, posicao + 1));
      }
    }
    return h("li", null, campos, nova && h("small", null, "nova"),
      !trava && botao(textos.tirar, { tipo: "discreto pequeno", "aria-label": `${textos.tirar} ${item[textos.campos[0][0]]}`, aoClicar: () => listas.retirar(lista, gravado) }), erro);
  }

  async function incluirNovo() {
    const vazio = novos.find((c) => !c.value.trim());
    if (vazio) { vazio.focus(); return; }
    const antes = listas.ver(lista).itens.length;
    acusar(erroDoNovo, "");
    try {
      await listas.incluir(lista, [lerCampos(novos)]);
      for (const campo of novos) campo.value = "";
      salvo.textContent = "salvo";
      novos[0].focus();
    } catch (falha) {
      acusar(erroDoNovo, frase(falha, antes + 1));
    }
  }

  async function incluirColadas() {
    const linhas = colagem.value.split("\n").map((texto, i) => ({ texto: texto.trim(), numero: i + 1 })).filter((l) => l.texto);
    if (!linhas.length) { colagem.focus(); return; }
    const antes = listas.ver(lista).itens.length;
    trocar(errosDaColagem);
    try {
      await listas.incluir(lista, linhas.map((l) => separar(l.texto)));
      colagem.value = "";
      blocoDeColar.open = false;
      salvo.textContent = `${plural(linhas.length, "linha acrescentada", "linhas acrescentadas")}`;
    } catch (falha) {
      const problemas = falha.problemas ?? [];
      trocar(errosDaColagem, problemas.length ? problemas.map((p) => h("li", null, `Linha ${linhas[p.linha - antes - 1]?.numero ?? p.linha}. ${p.mensagem}`)) : h("li", null, falha.message),
        problemas.length > 0 && h("li", null, "Nada foi acrescentado."));
    }
  }

  function separar(texto) {
    const [primeira, ...resto] = texto.split(lista === "sinonimos" ? /[\t;,]/ : /\t/).map((p) => p.trim());
    if (lista === "stopwords") return { palavra: texto };
    if (lista === "expressoes") return { expressao: primeira, forma: resto[0] ?? "" };
    return { variante: primeira, canonico: resto.join(" ") };
  }
  const lerCampos = (campos) => Object.fromEntries(textos.campos.map(([nome], i) => [nome, campos[i].value.trim()]));

  desenhar();
  return { elemento, atualizar: desenhar };
}

function campoDeTexto(rotulo, exemplo, valor = "") {
  return h("input", { type: "text", value: valor, "aria-label": rotulo, placeholder: exemplo, autocomplete: "off", spellcheck: "false" });
}
const erroVazio = () => h("p", { class: "erro-da-acao", id: novoId("erro"), role: "alert", hidden: true });
function acusar(elemento, texto) {
  elemento.textContent = texto;
  elemento.hidden = !texto;
}
/** Mensagem do servidor para uma posição, ou a frase geral. */
function frase(erro, posicao) {
  const minhas = erro.problemas?.filter((p) => p.linha === posicao).map((p) => p.mensagem) ?? [];
  return minhas.join(" ") || [erro.message, ...(erro.problemas ?? []).map((p) => p.mensagem)].join(" ");
}
