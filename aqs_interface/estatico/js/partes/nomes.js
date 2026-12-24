import { pedir, rota } from "../api.js";
import { adiar, escrever, h, novoId, trocar } from "../dom.js";
import { estado, gravarRodada } from "../estado.js";
import { numero } from "../formato.js";
import { botao } from "./acao.js";
import { botaoDeCopiar } from "./copiar.js";
import { recado } from "./recado.js";
import { recolhido } from "./recolhido.js";
import { corDaClasse } from "./termos.js";

const ESPERA_DO_TEXTO = 800;
const MAXIMO_DO_NOME = 120;
const CLASSES_MUDARAM = 409;
const LIMPAR = { nome: (texto) => texto.replace(/\s+/g, " ").trim(), nota: (texto) => texto.trim() };

/** O que foi escrito e ainda não está gravado, por rodada. Vive só na memória da página. */
const pendentes = new Map();
/** O que sobrou de uma divisão que mudou, até a pessoa dispensar. */
const perdidos = new Map();
let fila = Promise.resolve();
let atual = null;

addEventListener("beforeunload", (evento) => {
  atual?.salvarJa();
  // o navegador pergunta antes de recarregar enquanto houver texto sem gravar
  if ([...pendentes.values(), ...perdidos.values()].some((textos) => textos.size)) evento.preventDefault();
});

/** Grava o que ainda está no campo e espera as gravações em curso. */
export function terminarDeSalvar() {
  atual?.salvarJa();
  return fila;
}

/**
 * Guarda nome e leitura de cada classe e grava na rodada, um pedido por vez. `divisao`
 * identifica as classes que a tela desenhou: se já são outras, o servidor recusa e a
 * tela mostra o que foi escrito. `recarregar()` redesenha com as classes novas.
 * Devolve `{lugarDoPerdido, campoDoNome(classe), campoDaLeitura(classe), recadoDosAntigos(antigos)}`.
 */
export function guardaDeNomes(classes, { sinal, divisao, recarregar }) {
  const { editavel, id: r } = estado.rodada;
  const e = estado.estudo.id;
  const chaveDaRodada = `${e}/${r}`;
  const meus = textosDe(pendentes, chaveDaRodada);
  const nomes = Object.fromEntries(classes.map((c) => [c.classe, { nome: c.nome ?? "", nota: c.nota ?? "" }]));
  const campos = new Map();
  const esperas = [];
  const lugarDoPerdido = h("div", { class: "lugar-do-perdido" });
  let mudaram = false;

  // o que falhou numa abertura anterior desta tela não tem mais campo: vai para o recado
  for (const [chave, texto] of [...meus].filter(([, t]) => t.falhou)) perder(chave, texto);
  atual = { chaveDaRodada, desenhar: mostrarPerdidos, salvarJa: () => { for (const espera of esperas) espera.agora(); } };
  mostrarPerdidos();

  function perder(chave, texto) {
    textosDe(perdidos, chaveDaRodada).set(`${chave}-${novoId("texto")}`, texto);
    meus.delete(chave);
  }
  function mostrarPerdidos() {
    const textos = textosDe(perdidos, chaveDaRodada);
    if (!mudaram) trocar(lugarDoPerdido, textos.size > 0 && recadoDoPerdido(textos));
  }

  function anotar(classe, qual, valor) {
    const chave = `${qual}-${classe}`;
    if (nomes[classe][qual] === valor && !meus.get(chave)?.falhou) meus.delete(chave);
    else meus.set(chave, { classe, qual, texto: valor, falhou: meus.get(chave)?.falhou ?? false });
  }

  function gravar(classe, qual, valor, situacao) {
    const chave = `${qual}-${classe}`;
    anotar(classe, qual, valor);
    if (!meus.has(chave)) return;
    nomes[classe][qual] = valor;
    if (mudaram) { recusar(); return; }
    situacao.classList.remove("falhou");
    escrever(situacao, "salvando");
    fila = fila.then(async () => {
      if (mudaram) { falhar("As classes mudaram."); return; }
      try {
        // a pessoa pode já ter trocado de rodada: a gravação vai para a rodada em que ela escreveu
        const aqui = estado.rodada?.id === r && estado.estudo?.id === e;
        // o pedido leva todos os nomes, e grava junto o que tinha falhado em outra classe
        const enviados = structuredClone(nomes);
        const corpo = { nomes_classes: enviados, divisao: divisao ?? undefined };
        if (aqui) await gravarRodada(corpo);
        else await pedir(rota`/api/estudos/${e}/rodadas/${r}`, { metodo: "PUT", corpo });
        for (const [outra, t] of [...meus]) {
          if (t.texto !== enviados[t.classe][t.qual]) continue;
          meus.delete(outra);
          const peca = campos.get(outra);
          peca?.situacao.classList.remove("falhou");
          if (peca) escrever(peca.situacao, "salvo");
        }
      } catch (erro) {
        falhar(erro.message, erro.status === CLASSES_MUDARAM);
      }
    });

    function falhar(frase, outraDivisao = false) {
      meus.set(chave, { classe, qual, texto: nomes[classe][qual], falhou: true });
      situacao.classList.add("falhou");
      escrever(situacao, outraDivisao || mudaram ? "Não salvou: as classes mudaram." : `Não salvou. ${frase}`);
      if (!lugarDoPerdido.isConnected) {
        // a tela já é outra: o texto aparece quando esta rodada estiver aberta em Classes
        perder(chave, meus.get(chave));
        if (atual.chaveDaRodada === chaveDaRodada) atual.desenhar();
      } else if (outraDivisao || mudaram) recusar(frase);
    }
  }

  /** As classes da tela já não são as do servidor. Mostra o que ela escreveu e para de gravar. */
  function recusar(frase) {
    const lista = listaDoEscrito(meus);
    if (mudaram) { trocar(lugarDoPerdido.querySelector(".escritos"), [...lista.childNodes]); return; }
    mudaram = true;
    trocar(lugarDoPerdido, recado("erro", [h("p", null, frase), h("p", null, "O que você escreveu não foi salvo e está aqui embaixo. Depois de recarregar, ele continua nesta tela para você copiar."), lista], {
      titulo: "As classes mudaram", acoes: [
        copiarEscrito(meus),
        botao("Recarregar as classes", { tipo: "pequeno", emCurso: "Recarregando", aoClicar: async () => {
          for (const [chave, texto] of [...meus]) perder(chave, texto);
          await recarregar();
        } }),
      ],
    }));
  }

  function recadoDoPerdido(textos) {
    const elemento = recado("aviso", [h("p", null, "Foi escrito para uma divisão que mudou, ou o salvamento falhou. Copie e cole na classe certa."), listaDoEscrito(textos)], {
      titulo: "O que você escreveu e não foi salvo", acoes: [
        copiarEscrito(textos),
        botao("Dispensar", { tipo: "discreto pequeno", aoClicar: () => { textos.clear(); focarNoTitulo(elemento); trocar(lugarDoPerdido); } }),
      ],
    });
    return elemento;
  }

  function ligar(campo, classe, qual, situacao) {
    const limpo = () => LIMPAR[qual](campo.value);
    const espera = adiar(() => gravar(classe, qual, limpo(), situacao), ESPERA_DO_TEXTO);
    esperas.push(espera);
    campo.addEventListener("input", () => { anotar(classe, qual, limpo()); espera(); });
    campo.addEventListener("blur", () => { if (campo.value !== limpo()) campo.value = limpo(); espera.agora(); });
    sinal.addEventListener("abort", () => espera.agora(), { once: true });
    campos.set(`${qual}-${classe}`, { campo, situacao });
  }

  function campoDoNome({ classe }) {
    if (!editavel) return null;
    const situacao = h("span", { class: "situacao-do-campo", role: "status" });
    const campo = h("textarea", {
      class: "nome", rows: "1", maxlength: MAXIMO_DO_NOME, placeholder: "Dar um nome", spellcheck: "true", "aria-label": `Nome da classe ${classe}`,
      value: nomes[classe].nome,
      onkeydown: (evento) => { if (evento.key === "Enter") { evento.preventDefault(); campo.blur(); } },
    });
    ligar(campo, classe, "nome", situacao);
    return h("div", { class: "campo-do-nome" }, campo, situacao);
  }

  function campoDaLeitura({ classe }) {
    if (!editavel) return null;
    const id = novoId("leitura");
    const situacao = h("span", { role: "status", class: "situacao-do-campo" });
    const campo = h("textarea", { id, value: nomes[classe].nota, "aria-describedby": `${id}-ajuda` });
    ligar(campo, classe, "nota", situacao);
    return h("div", { class: "notas campo" }, h("label", { for: id }, `Sua leitura da classe ${classe}`), campo,
      h("p", { class: "ajuda" }, h("span", { id: `${id}-ajuda` }, "Salva sozinho, na pasta da rodada."), " ", situacao));
  }

  /** Nomes da divisão anterior, recolhidos, até a pessoa dispensar. */
  function recadoDosAntigos(antigos) {
    const itens = Object.entries(antigos ?? {}).filter(([, a]) => a.nome || a.nota);
    if (!itens.length) return null;
    const lista = () => [
      h("p", null, "O número da classe pode não ser o mesmo. Confira as palavras antes de usar um nome destes. Nome que já está na classe não é trocado."),
      h("ul", { class: "nomes-antigos" }, itens.map(([classe, antigo]) => itemAntigo(classe, antigo))),
    ];
    const dispensar = editavel && botao("Dispensar", { tipo: "discreto pequeno", emCurso: "Dispensando", title: "Os nomes continuam guardados na pasta da rodada.", aoClicar: async () => {
      await gravarRodada({ dispensar_nomes_antigos: true });
      focarNoTitulo(elemento);
      elemento.remove();
    } });
    const elemento = recado("aviso", recolhido(`Nomes que você deu à divisão anterior (${numero(itens.length)})`, lista), { acoes: dispensar ? [dispensar] : [] });
    return elemento;
  }
  function itemAntigo(classe, antigo) {
    const nome = antigo.nome || "sem nome";
    const texto = h("span", null, `Antiga classe ${classe}: ${nome}`, antigo.nota && h("small", null, antigo.nota));
    if (!editavel) return h("li", null, texto);
    const resposta = h("small", { role: "status" });
    const destino = h("select", { "aria-label": `Classe que recebe o nome "${nome}"` },
      h("option", { value: "" }, "Escolha a classe"), classes.map((c) => h("option", { value: c.classe }, `Classe ${c.classe}`)));
    const usar = botao("Usar este nome", { tipo: "pequeno", "aria-label": `Usar este nome: ${nome}`, aoClicar: () => {
      if (!destino.value) destino.focus();
      escrever(resposta, destino.value ? usarAntigo(antigo, destino.value) : "Escolha a classe antes.");
    } });
    return h("li", null, h("div", null, texto, resposta), h("div", { class: "acoes" }, destino, usar));
  }
  function usarAntigo(antigo, classe) {
    const vazios = ["nome", "nota"].filter((qual) => antigo[qual] && !valorAgora(classe, qual));
    for (const qual of vazios) {
      const peca = campos.get(`${qual}-${classe}`);
      if (peca) peca.campo.value = antigo[qual];
      gravar(classe, qual, antigo[qual], peca?.situacao ?? h("span"));
    }
    return vazios.length ? `Posto na classe ${classe}.` : `A classe ${classe} já tem um nome. Apague o dela antes de usar este.`;
  }
  const valorAgora = (classe, qual) => campos.get(`${qual}-${classe}`)?.campo.value.trim() ?? nomes[classe][qual];

  return { lugarDoPerdido, campoDoNome, campoDaLeitura, recadoDosAntigos };
}

/** Selo de marca-texto com o número da classe. */
export const seloDaClasse = (classe) => h("span", { class: ["marca", "selo", corDaClasse(classe)] }, `Classe ${classe}`);

function textosDe(mapa, chave) {
  if (!mapa.has(chave)) mapa.set(chave, new Map());
  return mapa.get(chave);
}

const rotuloDoEscrito = ({ classe, qual }) => `${qual === "nome" ? "Nome" : "Leitura"} da classe ${classe}`;

function listaDoEscrito(textos) {
  return h("ul", { class: "escritos" }, [...textos.values()].map((t) => h("li", null, h("strong", null, `${rotuloDoEscrito(t)}:`), ` ${t.texto || "vazio"}`)));
}

function copiarEscrito(textos) {
  return botaoDeCopiar("Copiar o que escrevi", () => [...textos.values()].map((t) => `${rotuloDoEscrito(t)}: ${t.texto}`).join("\n"));
}

function focarNoTitulo(elemento) {
  elemento.closest(".tela")?.querySelector("h1")?.focus({ preventScroll: true });
}
