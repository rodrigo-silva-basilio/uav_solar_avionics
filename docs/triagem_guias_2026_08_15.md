# Matriz de triagem dos guias — 15 de agosto de 2026

**O que é:** o resultado de confrontar cada afirmação dos guias sobre o estado do código
com o código que existe hoje. Cada linha tem ficheiro, número de linha, o que está lá, e o
que passa a estar.

**Porque existe:** os guias somam 9179 linhas. Relê-los a cada revisão é caro e é
precisamente como as afirmações desatualizadas sobrevivem — ninguém as confronta com a
fonte. Esta matriz é o confronto, feito uma vez, por procura direta.

**Método:** procura por padrão em todos os ficheiros, não leitura integral. Isso apanha
afirmações factuais desatualizadas, que é o alvo. **Não apanha** raciocínio que ficou
inválido sem mudar de palavras, e essa limitação está declarada de propósito.

---

## Índice

| Parte | Assunto |
|---|---|
| **1** | Classificação por nível |
| **2** | Duas contradições entre guias |
| **3** | As correções, guia a guia |
| **4** | O que se pode reescrever já, e o que espera |

---

# PARTE 1 — Classificação

| Guia | Linhas | Nível | Depende do HITL por terminar? |
|---|---|---|---|
| `guia_hitl_v4.md` | 681 | **reescrita** | **sim** — Parte E e H mudam com (f), (g), (c) |
| `guia_firmware_v3.md` | 768 | **reescrita** | **sim** — Parte J e as constantes |
| `guia_estado_geral_v3.md` | 517 | cirúrgica | **sim** — é o mapa de estado de tudo |
| `guia_placa_v3.md` | 874 | **cirúrgica, e urgente** | não |
| `guia_sombreamento_v2.md` | 828 | cirúrgica | não |
| `guia_controlo_v4.md` | 1073 | cirúrgica | parcialmente |
| `guia_simulacoes_v3.md` | 945 | confirmar | não |
| `guia_bancada_v3.md` | 500 | confirmar | não |
| `guia_bateria_v2.md` | 629 | intacto | não |
| `guia_literatura_v2.md` | 445 | intacto | não |
| `adenda_sombreamento_curvatura.md` | 222 | intacto | não |
| `ao_voltar_14_agosto.md` | 427 | **arquivar** | executado |
| `folha_alteracoes_2026_08_06.md` | 485 | arquivar | histórico |
| `cold_start_analysis.md` | 531 | intacto | não |
| `constants_check.md` | 254 | cirúrgica | não |

**O `ao_voltar_14_agosto.md` foi executado por completo** e as suas afirmações são agora
históricas. Mantê-lo como lista de tarefas ativa é enganador; arquivar é o correto.

---

# PARTE 2 — Duas contradições entre guias

Estas não são desatualizações. São afirmações que **se contradizem entre si hoje**, e
nenhuma das duas tinha sido apanhada.

## 2.1 O `D_MAX` tem duas justificações incompatíveis

| Guia | Linha | Diz |
|---|---|---|
| `guia_placa_v3.md` | 398-413 | *"A razão verdadeira é a janela de recarga a duty alto"*, e liga o `D_MAX = 0.90` ao bootstrap |
| `guia_firmware_v3.md` | Parte K | `D_MAX` \| 0.90 \| **folga de duty a baixa tensão, não o bootstrap** |

**O `check_constants.py` decide:** o bootstrap carrega a **100% até D = 0.98**, e só a 0.98
cai a zero. A restrição que morde é o duty que a missão exige — pior caso 0.8508, folga de
0.0492.

**O `guia_firmware_v3` está certo e o `guia_placa_v3` está errado.** A correção foi aplicada
a um e não ao outro. O `guia_estado_geral_v3.md`, F.7, regista o `guia_placa_v3` como *"não
revisto, sem erros conhecidos"* — e havia um.

`[I]` Nota de âmbito: o guia da placa continua certo sobre o **dimensionamento** do C6. A
tabela de recarga em E.3 é boa análise; o que está errado é a conclusão de que é ela a
limitar o `D_MAX`.

## 2.2 A re-ancoragem é dada como inútil num sítio e como valiosa noutro

| Guia | Linha | Diz |
|---|---|---|
| `guia_simulacoes_v3.md` | 572 | **"A re-ancoragem não ajuda."** Testado com e sem: 42.1% nos dois casos |
| `guia_sombreamento_v2.md` | 254 | `[F]` **"A re-ancoragem não ajuda."** Captura idêntica |
| `guia_hitl_v4.md` | 371 | *"o P&O confunde-se e a **re-ancoragem recupera**"* |
| `guia_hitl_v4.md` | 583 | η no bordo de nuvem: **~96.7% com re-ancoragem, ~93.1% sem** |

Os dois primeiros referem-se a sombreamento parcial e os dois últimos a bordo de nuvem,
portanto não é contradição estrita. **Mas os 96.7% nunca foram medidos**, e a medição de 15
de agosto dá **96.24% sem re-ancoragem** — dentro de meio ponto do valor que o guia atribuía
a tê-la.

**Conclusão:** o ganho atribuído à re-ancoragem não sobrevive a nenhum dos dois testes.
Deixa de ser trabalho pendente e passa a decisão fechada: não se implementa.

`[I]` Confiança média em que os 96.7% fossem simplesmente uma estimativa otimista.
Alternativa não excluída: a previsão foi feita com outro passo de MPPT ou outro modelo de
malha. **Vale confirmar antes de citar na tese** — é o tipo de número que um júri pede para
justificar.

## 2.3 E uma ligação nova entre guias, que não é contradição

O `params.h` passou a declarar `ADC_VREF_V = 3.3f`, e o `P_ZERO_W` depende dele. O
`guia_placa_v3.md`, linha 553, descreve **um pico de ~18 dB no rail que alimenta o VREF+**
por ressonância do ferrite FB1 a 152 kHz.

**O limiar de potência nula do seguidor depende agora de um rail que o guia da placa
identifica como tendo um problema de ressonância conhecido.** Não invalida nada — o
`P_ZERO_W` são dois LSB e tem margem — mas a ligação merece ficar escrita, porque é
exatamente o género de acoplamento que se descobre tarde.

---

# PARTE 3 — As correções, guia a guia

## 3.1 `guia_placa_v3.md` — cirúrgica, e não depende do HITL

| Linha | Está | Passa a |
|---|---|---|
| 398-413 | o bootstrap limita o `D_MAX` | **folga de duty a baixa tensão**; o bootstrap carrega a 100% até 0.98 |
| 490 | arranque a frio preso no duty máximo, 58.7% de captura | corrigido; hoje 99.99% e determinista |
| 553 | pico de 18 dB no rail do VREF+ | acrescentar que o `P_ZERO_W` do seguidor depende deste rail |

**É o único guia com uma afirmação factualmente errada que não depende de trabalho por
fazer.** Pode ser corrigido já.

## 3.2 `guia_hitl_v4.md` — reescrita, espera pelo HITL

| Linha | Está | Passa a |
|---|---|---|
| 8 | *"Falta o lançador"* | escrito e verificado |
| 294 | planta com 22 verificações | **24** |
| 365 | *"Sete estímulos"*, "três primeiros / quatro últimos" | **oito**; a prosa soma sete |
| 371 | *"a re-ancoragem recupera"* | não implementada, e o ganho não se confirma |
| **391** | *"`mppt_global_sweep()` está declarada com corpo vazio"* | **falso; não existe** |
| 505 | ruído analógico é a única incógnita nas margens | mantém-se verdadeiro |
| 559 | deteção com 26 verificações | **31** |
| 582-583 | η previstos | **99.76% e 96.24% medidos** |
| 588 | sombreamento ~42% | por medir |
| 613 | 46 verificações | **54** |
| 615 | planta, 22 verificações | **24** |
| 616-617 | *"Lançador e registo — por escrever"* | **linha duplicada**, e já não é verdade |
| 633 | *"fecha a única incógnita de timing"* | **medida: 1.22%** |
| 652 | 15 a 22 ago: lançador e matriz | parcialmente feito |

## 3.3 `guia_firmware_v3.md` — reescrita, espera pelo HITL

| Linha | Está | Passa a |
|---|---|---|
| 54-56 | 11 / 9 / 26 verificações | 11 / **12** / **31** |
| 61 | *"Setenta e cinco verificações automáticas"* | **117**, com a tabela discriminada |
| 162, 576 | o orçamento mede-se na placa | **medido** |
| 651 | planta, 22 verificações | **24** |
| 653 | *"Os sete estímulos"* | **oito**, quatro medidos |
| 665 | passo 5, orçamento da ISR | **feito, 15 ago** |
| 671 | *"fecha a única incógnita de timing"* | **medida** |
| 713 | `T_SENSOR_MIN/MAX_C` — *"por implementar"* | **implementado** |
| 741 | Orçamento da ISR — *"por medir"* | **133 típico, 207 pior caso** |
| 744 | banda do NTC — *"por implementar"* | **implementada, com flag no protocolo** |
| Parte K | — | acrescentar `ADC_VREF_V`, `ADC_COUNTS`, `P_ZERO_W` |

## 3.4 `guia_estado_geral_v3.md` — cirúrgica, mas é o mapa

| Linha | Está | Passa a |
|---|---|---|
| 128 | *"75 verificações automáticas, 6 ago"* | **117, 15 ago** |
| 133 | *"planta escrita; falta o lançador"* | lançador escrito, quatro estímulos medidos |
| 202 | Lançador do HITL — 15 a 22 ago | feito |
| 391 | planta, 22 verificações | **24** |
| 393 | *"Os sete estímulos"* | **oito** |
| 395 | passo 5, orçamento da ISR | **feito** |
| 443 | ruído analógico, única incógnita no controlo | mantém-se |
| 468 | *"75 verificações automáticas"* | **117** |
| F.7, linha 367 | `guia_placa_v3` — *"não revisto, sem erros conhecidos"* | **tinha um erro; ver 2.1** |

**Deixar para o fim.** É o documento que descreve o estado de todos os outros, portanto só
faz sentido depois de os outros estarem revistos.

## 3.5 `guia_sombreamento_v2.md` — uma linha

| Linha | Está | Passa a |
|---|---|---|
| **603** | *"a função `mppt_global_sweep()` está declarada com corpo vazio"* | **falso; não existe** |

**A mesma afirmação falsa em dois guias.** Propagou-se de um para o outro sem nunca ter sido
verdadeira. O resto do guia não depende do HITL e parece intacto.

## 3.6 `guia_controlo_v4.md` — confirmar, sobretudo a Parte L

A Parte L descreve o limite fundamental do P&O e diz que a limitação do planalto **fica
registada como limitação conhecida, não como defeito a corrigir**. Isso continua verdadeiro
para planaltos reais, e o `test_mppt.c` passou a ter um teste que o exercita de facto.

**Mas o caso de potência nula foi corrigido**, e o guia não distingue os dois. Merece a
distinção: potência nula é agora tratada; planalto real não é.

Também: linha 729, *"o teste (e) do HITL é o juiz final"* sobre o `KI_CC`. **O teste (e)
correu.** O `KI_CC` de 9.66399 não foi contrariado, mas o que a corrida encontrou foram dois
defeitos noutro sítio. Vale registar que o juiz falou.

## 3.7 `constants_check.md` — uma nota

O documento está correto e foi commitado. Falta acrescentar as três constantes novas —
`ADC_VREF_V`, `ADC_COUNTS`, `P_ZERO_W` — com a mesma disciplina de proveniência das outras
22, porque o `P_ZERO_W` é derivado e a derivação deve ficar escrita algures que não seja só
um comentário no header.

---

# PARTE 4 — O que se faz já e o que espera

## 4.1 Pode ser corrigido agora

| Guia | Porquê não depende do HITL |
|---|---|
| `guia_placa_v3.md` | o `D_MAX` é uma questão de hardware, já resolvida |
| `guia_sombreamento_v2.md` | uma linha, sobre uma função que não existe |
| `constants_check.md` | as três constantes novas estão fechadas |

## 4.2 Espera pelos casos (f), (g) e (c)

| Guia | O que falta saber |
|---|---|
| `guia_hitl_v4.md` | a Parte H fica incompleta sem o handoff CV→CC e o regresso |
| `guia_firmware_v3.md` | a Parte J e o estado das constantes seguem o HITL |
| `guia_estado_geral_v3.md` | é o espelho de todos os outros |

## 4.3 Provavelmente intactos, mas por confirmar

`guia_bancada_v3.md`, `guia_bateria_v2.md`, `guia_literatura_v2.md`,
`guia_simulacoes_v3.md`, `adenda_sombreamento_curvatura.md`.

**Não foram lidos na íntegra.** A procura por padrão não devolveu afirmações desatualizadas
sobre o estado do código, mas isso não é o mesmo que confirmar que estão certos. `[I]`
Confiança média em que estejam intactos; alta em que não tenham afirmações erradas sobre o
firmware ou o HITL, que é o que mudou.

## 4.4 O que esta matriz não apanha

**Raciocínio que ficou inválido sem mudar de palavras.** Uma frase que diga "o HITL vai
mostrar X" continua gramaticalmente correta depois de o HITL mostrar não-X, e a procura por
padrão não a distingue.

O caso 2.2 é um exemplo de como isso se apanha: não por ler, mas por **cruzar duas
afirmações sobre o mesmo assunto em documentos diferentes**. Vale a pena, na reescrita,
listar cada grandeza que aparece em mais de um guia e confirmar que dizem o mesmo — foi
assim que o `D_MAX` e a re-ancoragem apareceram.
