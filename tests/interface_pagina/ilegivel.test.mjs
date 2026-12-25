import assert from "node:assert/strict";
import test from "node:test";
import { modulo, responderCom } from "./dom.mjs";

const { abrirListas } = await import(modulo("telas/calibrar_dados.js"));
const { editorDaLista } = await import(modulo("telas/calibrar_listas.js"));

const vazia = { itens: [], total: 0, preparada: true, problemas: [], pendentes: { incluir: [], retirar: [] }, perdida: false, ilegivel: false, tem_copia: false };

test("a lista que não abre não se mostra como vazia, e recuperar traz os itens", async () => {
  responderCom(({ endereco, metodo }) => {
    if (!endereco.includes("/stopwords")) return { dados: vazia };
    if (metodo === "POST") return { dados: { ...vazia, itens: [{ palavra: "casa", linha: 1, aplicada: true }], total: 1 } };
    return { dados: { ...vazia, ilegivel: true, tem_copia: true, problemas: [{ mensagem: "O arquivo está danificado ou não é de texto puro." }] } };
  });
  const listas = await abrirListas("e1", "r01", new AbortController().signal);
  const editor = editorDaLista("stopwords", { listas, razaoDaTrava: () => "Recupere.", aoFalhar: () => {} });
  assert.deepEqual(listas.ilegiveis(), ["stopwords"]);
  assert.match(editor.elemento.textContent, /não pode ser lida agora/);
  assert.doesNotMatch(editor.elemento.textContent, /Nenhuma palavra tirada ainda/);
  await listas.recuperar("stopwords");
  assert.deepEqual(listas.ilegiveis(), []);
  assert.doesNotMatch(editor.elemento.textContent, /não pode ser lida agora/);
});
