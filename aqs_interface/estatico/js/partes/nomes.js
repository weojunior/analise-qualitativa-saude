import { pedir, rota } from "../api.js";
import { adiar, escrever, h, novoId } from "../dom.js";
import { estado, gravarRodada } from "../estado.js";
import { recado } from "./recado.js";
import { corDaClasse } from "./termos.js";

const ESPERA_DA_NOTA = 800;
const MAXIMO_DO_NOME = 120;

/**
 * Guarda nome e leitura de cada classe e grava na rodada, um pedido por vez.
 * Devolve `{campoDoNome(classe), campoDaLeitura(classe), recadoDosAntigos(antigos)}`.
 */
export function guardaDeNomes(classes, { sinal }) {
  const { editavel, id: r } = estado.rodada;
  const e = estado.estudo.id;
  const nomes = Object.fromEntries(classes.map((c) => [c.classe, { nome: c.nome ?? "", nota: c.nota ?? "" }]));
  const campos = new Map();
  const falharam = new Set();
  let fila = Promise.resolve();

  function gravar(classe, qual, valor, situacao) {
    const chave = `${qual}-${classe}`;
    if (nomes[classe][qual] === valor && !falharam.has(chave)) return;
    nomes[classe][qual] = valor;
    situacao.classList.remove("falhou");
    escrever(situacao, "salvando");
    fila = fila.then(async () => {
      try {
        // a pessoa pode já ter trocado de rodada: a gravação vai para a rodada em que ela escreveu
        const aqui = estado.rodada?.id === r && estado.estudo?.id === e;
        if (aqui) await gravarRodada({ nomes_classes: nomes });
        else await pedir(rota`/api/estudos/${e}/rodadas/${r}`, { metodo: "PUT", corpo: { nomes_classes: nomes } });
        falharam.delete(chave);
        if (nomes[classe][qual] === valor) escrever(situacao, "salvo");
      } catch (erro) {
        falharam.add(chave);
        situacao.classList.add("falhou");
        escrever(situacao, `Não salvou. ${erro.message}`);
      }
    });
  }

  function campoDoNome({ classe }) {
    if (!editavel) return null;
    const situacao = h("span", { class: "situacao-do-campo", role: "status" });
    const campo = h("textarea", {
      class: "nome", rows: "1", maxlength: MAXIMO_DO_NOME, placeholder: "Dar um nome", spellcheck: "true", "aria-label": `Nome da classe ${classe}`,
      value: nomes[classe].nome,
      onkeydown: (evento) => { if (evento.key === "Enter") { evento.preventDefault(); campo.blur(); } },
      onchange: () => { campo.value = campo.value.replace(/\s+/g, " ").trim(); gravar(classe, "nome", campo.value, situacao); },
    });
    campos.set(`nome-${classe}`, { campo, situacao });
    return h("div", { class: "campo-do-nome" }, campo, situacao);
  }

  function campoDaLeitura({ classe }) {
    if (!editavel) return null;
    const id = novoId("leitura");
    const situacao = h("span", { role: "status", class: "situacao-do-campo" });
    const adiada = adiar(() => gravar(classe, "nota", campo.value.trim(), situacao), ESPERA_DA_NOTA);
    const campo = h("textarea", { id, value: nomes[classe].nota, "aria-describedby": `${id}-ajuda`, oninput: () => adiada(), onblur: () => adiada.agora() });
    sinal.addEventListener("abort", () => adiada.agora(), { once: true });
    campos.set(`nota-${classe}`, { campo, situacao });
    return h("div", { class: "notas campo" }, h("label", { for: id }, `Sua leitura da classe ${classe}`), campo,
      h("p", { class: "ajuda" }, h("span", { id: `${id}-ajuda` }, "Salva sozinho, na pasta da rodada."), " ", situacao));
  }

  function recadoDosAntigos(antigos) {
    const usar = (antigo, classe) => {
      for (const qual of ["nome", "nota"]) {
        const peca = campos.get(`${qual}-${classe}`);
        if (nomes[classe][qual] || !antigo[qual]) continue;
        if (peca) peca.campo.value = antigo[qual];
        gravar(classe, qual, antigo[qual], peca?.situacao ?? h("span"));
      }
      campos.get(`nome-${classe}`)?.campo.focus();
    };
    const escolha = (antigo) => h("select", {
      "aria-label": `Usar "${antigo.nome || antigo.nota}" em qual classe`,
      onchange: (evento) => { usar(antigo, evento.currentTarget.value); evento.currentTarget.value = ""; },
    }, h("option", { value: "" }, "Usar como ponto de partida"), classes.map((c) => h("option", { value: c.classe }, `na classe ${c.classe}`)));
    return recado("aviso", [
      h("p", null, "Os nomes que você deu são de uma divisão anterior, e o número da classe pode não ser o mesmo. Confira as palavras antes de aproveitar. Só o campo vazio é preenchido."),
      h("ul", { class: "nomes-antigos" }, Object.entries(antigos).map(([numero, antigo]) => h("li", null,
        h("span", null, `Antiga classe ${numero}: ${antigo.nome || "sem nome"}`, antigo.nota && h("small", null, antigo.nota)),
        editavel && escolha(antigo)))),
    ], { titulo: "Nomes de outra divisão" });
  }
  return { campoDoNome, campoDaLeitura, recadoDosAntigos };
}

/** Selo de marca-texto com o número da classe. */
export const seloDaClasse = (classe) => h("span", { class: ["marca", "selo", corDaClasse(classe)] }, `Classe ${classe}`);
