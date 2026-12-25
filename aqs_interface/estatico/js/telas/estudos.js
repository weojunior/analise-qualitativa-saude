import { pedir } from "../api.js";
import { h, novoId, trocar } from "../dom.js";
import { estado, mudar } from "../estado.js";
import { data, plural } from "../formato.js";
import { botao } from "../partes/acao.js";
import { secao, topoDaTela } from "../partes/topo.js";
import { endereco, ir } from "../rotas.js";

export const titulo = "AQS";
const MAXIMO_DO_NOME = 120;

/** Tela de entrada: abrir, criar e os estudos recentes. */
export function mostrar({ alvo }) {
  const { recentes, versao, ambiente } = estado.geral;
  const passo = h("div", { class: "passo-de-abrir" });
  const abrirExemplo = () => pedir("/api/estudos/exemplo", { corpo: {} }).then(entrar);
  const tirar = async (id) => {
    mudar({ geral: await pedir("/api/recentes/tirar", { corpo: { id } }) });
    mostrar({ alvo });
    alvo.querySelector(".entrada-do-estudo .botao").focus();
  };
  trocar(alvo,
    topoDaTela({ titulo, resumo: "Análise de entrevistas e grupos focais, neste computador." }),
    h("div", { class: "acoes entrada-do-estudo" },
      botao("Abrir um estudo", { tipo: "principal-acao", emCurso: "Escolhendo a pasta", aoClicar: () => escolherEAbrir(passo) }),
      botao("Criar um estudo", { aoClicar: () => { mostrarCriacao(passo); } })),
    passo,
    recentes.length ? secao("Estudos recentes", h("ul", { class: "recentes" }, recentes.map((r) => montarRecente(r, tirar)))) : primeiroUso(abrirExemplo),
    recentes.length > 0 && !recentes.some((r) => r.exemplo) && h("div", { class: "secao" },
      h("p", null, "Para conhecer as telas sem usar dado seu, abra o exemplo, com texto inventado."),
      h("div", { class: "acoes" }, botao("Abrir o exemplo", { emCurso: "Abrindo", aoClicar: abrirExemplo }))),
    h("p", { class: "secao ajuda" }, h("span", null, `AQS ${versao}. `, ambiente.situacao === "falha" && "Falta algo no computador para rodar todas as análises. ",
      h("a", { href: endereco("ambiente") }, "Ver o ambiente"), " ", h("a", { href: endereco("cores") }, "Escolher as cores das figuras"))));
}

function montarRecente({ id, nome, caminho, existe, ultima_rodada: ultima }, tirar) {
  const quando = ultima && `${ultima.nome}, ${data(ultima.em)}`;
  return h("li", null,
    existe ? h("a", { href: endereco("entrada", { e: id }) }, nome) : h("span", { class: "sumiu" }, nome),
    h("span", { class: "quando" }, existe ? quando : ["pasta não encontrada ", botao("Tirar da lista", { tipo: "discreto pequeno", "aria-label": `Tirar da lista, ${nome}`, emCurso: "Tirando", aoClicar: () => tirar(id) })]),
    h("p", { class: "ajuda" }, caminho));
}

function primeiroUso(abrirExemplo) {
  return secao("Como começar",
    h("ol", { class: "ciclo" },
      h("li", null, "Junte as transcrições numa pasta, um arquivo por entrevista ou grupo."),
      h("li", null, "Troque nomes, datas e lugares por marcadores."),
      h("li", null, "Abra essa pasta aqui e tire as palavras que não dizem nada sobre o tema.")),
    h("p", null, "O exemplo tem texto inventado e mostra todas as telas."),
    h("div", { class: "acoes" }, botao("Abrir o exemplo", { emCurso: "Abrindo", aoClicar: abrirExemplo })));
}

async function escolherEAbrir(passo) {
  trocar(passo);
  const { caminho } = await pedir("/api/escolher-pasta", { corpo: { titulo: "Escolha a pasta do estudo", tipo: "pasta" } });
  if (caminho) await abrir(passo, caminho);
}

async function abrir(passo, caminho, corpus) {
  const resposta = await pedir("/api/estudos/abrir", { corpo: corpus ? { caminho, corpus } : { caminho } });
  if (resposta.aberto) entrar(resposta);
  else mostrarCandidatas(passo, resposta);
}

/** A pasta não tem estudo ainda: pergunta onde estão os documentos. */
function mostrarCandidatas(passo, { caminho, candidatas, propria_pasta: propria }) {
  const usar = (onde, corpus) => botao("Usar esta", { emCurso: "Abrindo", aoClicar: () => abrir(passo, onde, corpus), "aria-label": `Usar esta pasta, ${corpus}` });
  const linha = (nome, documentos, b) => h("li", null, h("span", null, nome), h("span", { class: "quando" }, plural(documentos, "documento", "documentos")), b);
  const itens = propria ? [linha(propria.corpus, propria.documentos, usar(propria.abrir, propria.corpus))]
    : candidatas.map((c) => linha(c.corpus, c.documentos, usar(caminho, c.corpus)));
  const cabeca = h("h2", { tabindex: "-1" }, itens.length ? "Onde estão os documentos?" : "Não achei documentos nesta pasta");
  trocar(passo, h("section", { class: "secao" }, cabeca,
    h("p", { class: "ajuda" }, caminho),
    itens.length > 0 && h("p", null, propria ? "Esta pasta já é a dos documentos. O AQS guarda as rodadas na pasta de cima, ao lado dela." : "O AQS guarda as rodadas ao lado da pasta escolhida e não muda os documentos."),
    itens.length ? h("ul", { class: "recentes candidatas" }, itens)
      : h("p", null, "O AQS lê .txt, .docx, .pdf, .odt, .md, .csv e .xlsx. Ponha os arquivos numa subpasta e abra de novo.")));
  cabeca.focus();
}

function mostrarCriacao(passo) {
  let lugar = null;
  const nome = h("input", { type: "text", id: novoId("nome"), maxlength: MAXIMO_DO_NOME, autocomplete: "off" });
  const onde = h("p", { class: "ajuda" }, "Escolha uma pasta fora de repositório Git.");
  const erro = h("p", { class: "erro-da-acao", role: "alert" });
  const escreverOnde = () => { if (lugar) onde.textContent = `${lugar}/${nome.value.trim() || "nome do estudo"}`; };
  const criar = async () => {
    erro.textContent = "";
    if (!nome.value.trim()) { erro.textContent = "Escreva o nome do estudo."; nome.focus(); return; }
    if (!lugar) { erro.textContent = "Escolha onde guardar."; return; }
    entrar(await pedir("/api/estudos/criar", { corpo: { nome: nome.value.trim(), pasta: lugar } }));
  };
  const escolher = async () => {
    const { caminho } = await pedir("/api/escolher-pasta", { corpo: { titulo: "Onde guardar o estudo", tipo: "pasta" } });
    lugar = caminho ?? lugar;
    escreverOnde();
  };
  nome.addEventListener("input", escreverOnde);
  trocar(passo, h("section", { class: "secao criacao" }, h("h2", null, "Criar um estudo"),
    h("div", { class: "campo" }, h("label", { for: nome.id }, "Nome"), nome, h("p", { class: "ajuda" }, "Vira o nome da pasta. Não use nome de pessoa.")),
    h("div", { class: "campo" }, h("strong", null, "Onde guardar"), h("div", { class: "acoes" }, botao("Escolher pasta", { emCurso: "Escolhendo", aoClicar: escolher })), onde),
    erro,
    h("div", { class: "acoes" }, botao("Criar", { tipo: "principal-acao", emCurso: "Criando", aoClicar: criar, aoFalhar: (e) => { erro.textContent = e.message; } }),
      botao("Cancelar", { tipo: "discreto", aoClicar: () => { trocar(passo); } }))));
  nome.focus();
}

const entrar = ({ estudo }) => ir(endereco("entrada", { e: estudo.id }));
