# Folha de alterações — 15 de agosto de 2026

**O que é:** tudo o que mudou, foi medido ou foi desmentido no dia 15 de agosto, com a
localização exata nos guias. Substitui a necessidade de reler os guias à procura do que
está desatualizado.

**Porque existe:** o calendário reserva 23 a 27 de agosto para escrita. Escrever a partir
de guias com afirmações falsas é como o erro chega ao documento final, e esse é o modo de
falha recorrente já identificado no `guia_firmware_v3.md`, Parte I.

**Estado do repositório no fim do dia:** tudo commitado e publicado.

---

## Índice

| Parte | Assunto |
|---|---|
| **1** | Os três defeitos de firmware encontrados pelo HITL |
| **2** | As medições novas |
| **3** | Alterações ao código, ficheiro a ficheiro |
| **4** | Correções aos guias, com localização |
| **5** | Decisões de projeto que mudaram |
| **6** | O que continua por fazer |
| **7** | O que o dia ensinou sobre método |

---

# PARTE 1 — Os três defeitos

Todos encontrados a correr **um único estímulo**, o (e), arranque a frio. Nenhum era
detetável pelos testes unitários.

## 1.1 Duty zero não é o mesmo que andar aberto

**Onde:** no lançador do HITL, não no firmware.

O `hal_hitl.c` força `duty = 0` quando o andar está desligado, com o comentário correto de
que o modelo não deve integrar potência que não fluiu. Mas **zero na planta significa
low-side a conduzir 100% do período**, o que põe −24 V aos terminais do indutor. A corrente
correu para −328 A nas mil tramas antes de o supervisor arrancar.

**Correção:** `supervisor_wants_pwm()` passa a viajar na trama como `HITL_FLAG_PWM_ON`. A
planta ganhou um estado topológico distinto, com o díodo de corpo do low-side a bloquear a
inversão.

**Porque é que era invisível:** o `test_protocol.py` envia todas as tramas de uma vez e lê
as respostas no fim, o que só é válido quando o estímulo não depende da resposta.

## 1.2 A semente do seguidor era inatingível

**Onde:** `main.c`, `mppt_init(&mppt, V_REF_MAX_V)`.

`V_REF_MAX_V` são 62 V. O `Voc` vai de 52.2 V a 60 °C até 64.3 V a −20 °C, portanto a
semente só era atingível na ponta fria do envelope. Acima do `Voc` a malha desce o duty até
ao `d_min`, onde `d·V_pv = V_bus` e a corrente é nula.

**Sintoma:** um único valor de duty em 29 001 tramas, potência zero, três segundos
simulados. **Equilíbrio estável em zero, em qualquer dia acima de −20 °C.**

**Correção:** semear com `m.v_pv − MPPT_STEP_V`, o `Voc` medido com o andar ainda aberto.

**Porque é que era invisível:** o `cold_start.py` simula o modelo do controlo, não este
código; o `test_mppt.c` inicializa o seguidor diretamente e nunca passa pelo `main.c`.

## 1.3 A inversão no empate a potência nula

**Onde:** `mppt.c`, `if (p_now <= s->p_prev) direction = -direction`.

Com o array a não dar nada, o empate não significa "estás no máximo", significa "não há
informação". Inverter nesse caso faz a referência alternar entre dois pontos em vez de
caminhar. Depois da correção 1.2 o bloqueio deixou de ser permanente e passou a durar 5131
tramas.

**O que o libertava era arredondamento.** A trama de libertação passou de 6054 para 2727
com uma variação de 0.1% na irradiância, e 1000 e 1001 W/m² libertaram na mesma trama ao
dígito. **O tempo de arranque não era uma grandeza de projeto.** Na placa, com ruído de ADC
em vez de arredondamento determinístico, o comportamento seria diferente outra vez.

**Correção:** manter o sentido quando ambas as leituras estão abaixo de `P_ZERO_W`.

---

# PARTE 2 — As medições

## 2.1 Revisão de silício

| | |
|---|---|
| `DBGMCU_IDCODE` | `0x20036469` |
| `REV_ID` | `0x2003`, marcação X |
| Errata do multiplexer do ADC (ES0430) | **corrigida nesta revisão** |
| Peça | Nucleo-G474RE, não a placa do PDU |

As peças da placa têm de ser lidas separadamente quando chegarem.

## 2.2 Orçamento de ciclos do `control_step`

Medido no Nucleo a 170 MHz, com modo boost, 4 estados de espera na flash, prefetch e as duas
caches ligadas — a configuração de produção.

| | típico | pior caso | % de 17 000 ciclos |
|---|---|---|---|
| hard float | 133 | **207** | **1.22%** |
| soft float | 1578 | 1695 | 9.97% |

**Sobram 16 793 ciclos** para o ADC, a escrita no HRTIM e a entrada e saída da interrupção,
que juntos são centenas de ciclos. Margem de duas ordens de grandeza.

**O resultado secundário vale por si:** mesmo com o ABI de vírgula flutuante mal
configurado, o firmware caberia com 10% do período. O rácio de 8.2× é também a prova de que
a FPU está a ser usada.

**Âmbito declarado:** mede o `control_step` isolado, não a ISR completa.

## 2.3 Arranque a frio, depois das correções

| | |
|---|---|
| Corrente a fluir | trama **1665** |
| A 999, 1000 e 1001 W/m² | **a mesma trama, ao dígito** |
| η assente | **99.99%** |
| `V_pv` | 48.46 V contra um pico de 48.42 V |
| Dither | dois passos de `MPPT_STEP_V`, centrado no pico |

## 2.4 A matriz de estímulos

| Caso | η sob estímulo | Pior instante | Critério do guia |
|---|---|---|---|
| (a) manobra, 0.26%/10 ms | **99.76%** | 98.53% | ~99.7%, mínimo 98% |
| (b) bordo de nuvem, 5%/10 ms | **96.24%** | 70.23% | 93.1% sem re-ancoragem |
| (d) manobra a 100 W/m², 60 °C | 99.81% | 98.79% | sem número |
| (d2) nuvem a 100 W/m², 60 °C | **93.93%** | 60.09% | sem número |

**O (a) valida o modelo de controlo contra firmware real.** 99.76% contra 99.7% previstos, e
o pior instante 0.53 pontos acima do mínimo previsto.

**O (b) contraria o guia no sentido favorável.** 96.24% sem re-ancoragem, contra os 93.1%
previstos — quase o valor que o guia atribuía a *ter* re-ancoragem.

**O (d) tal como formulado não expõe nada.** Uma rampa de fração fixa é dez vezes mais fraca
em termos absolutos a 100 W/m² do que a 1000. Foi preciso o (d2), com a taxa do bordo de
nuvem, para o efeito aparecer: **2.31 pontos de perda, e dez pontos no pior instante.**

`[I]` Parte dos 2.31 pontos pertence ao planalto de potência e não à lentidão da malha: no
fundo da rampa o array dá cerca de 3 W. Separar-se-ia limitando o piso a 50 W/m² em vez de
15. O resultado principal não depende disso.

---

# PARTE 3 — Alterações ao código

| Ficheiro | Alteração |
|---|---|
| `params.h` | `ADC_VREF_V`, `ADC_COUNTS`, `ADC_LSB_V`, `P_ZERO_W` acrescentados |
| `mppt.c` | mantém o sentido abaixo de `P_ZERO_W` |
| `main.c` | semeia o seguidor com `m.v_pv − MPPT_STEP_V`; emite duas flags novas; passa `v_ref` e `i_limit` |
| `hitl_protocol.h` | `HITL_FLAG_T_SENSOR_BAD` (bit 5), `HITL_FLAG_PWM_ON` (bit 6), `v_ref` e `i_limit` na trama de saída |
| `hal_hitl.c` | `hitl_set_status` com dois argumentos novos |
| `protocol.py` | espelho das duas flags e dos dois campos |
| `hitl_plant.py` | `step(duty, pwm_on)`; andar aberto como topologia distinta |
| `run_hitl.py` | **novo** — lançador em lock-step |
| `stimuli.py` | **novo** — casos (a), (b), (d), (d2) |
| `test_mppt.c` | verificação do planalto dividida em duas |
| `firmware/Makefile` | **novo** |
| `bench/` | **novo** — orçamento de ciclos, sem HAL da ST |
| `tools/check_constants.py` | lê o `params.h` em vez de copiar |

## 3.1 A trama de saída mudou de tamanho

**14 → 22 bytes.** `v_ref` e `i_limit` entraram a seguir ao `duty`.

Ambos são entradas do `control_step` que o modelo não via, portanto toda a leitura de uma
corrida inferia a referência a partir da tensão a que a planta assentava. **Essa inferência
falhou três vezes num dia.** A terceira foi a mais instrutiva: a referência estava a oscilar
com período de 200 tramas e o meu amostrador de 400 em 400 mostrou uma linha reta.

## 3.2 As contagens de verificações, medidas

| Ficheiro | Antes | Agora |
|---|---|---|
| `test_control.c` | 11 | 11 |
| `test_mppt.c` | 9 | **12** |
| `test_supervisor.c` | 26 | **31** |
| `test_protocol.py` | não declarado | 13 |
| `test_pv_source.py` | 16 | 16 |
| `test_hitl_plant.py` | 22 | **24** |
| **Subtotal** | | **107** |
| `test_shared_constants.py` | 10 constantes | 10 constantes |
| **Total** | 75 | **117** |

**Os 75 originais decompõem-se em 11 + 9 + 26 + 13 + 16 = 75**, exato. Excluíam
deliberadamente as constantes partilhadas e foram escritos antes de a planta existir.

**Substituir o agregado por esta tabela nos guias.** Um número solto é o que produziu os
quatro erros de contagem: ninguém o consegue verificar sem refazer a soma toda.

---

# PARTE 4 — Correções aos guias

## 4.1 `guia_hitl_v4.md`

| Onde | Está | Passa a |
|---|---|---|
| I.1, pré-requisitos | `46 verificações automáticas` | `54` (11+12+31) |
| I.1 | `Modelo da planta, 22 verificações` | `24` |
| I.1 | `Lançador e registo — por escrever` | escrito, e a linha está **duplicada** |
| D.1 | `com 22 verificações` | `24` |
| G.6 | `cobre a deteção com 26 verificações` | `31` |
| Parte E, cabeçalho | `Sete estímulos` | **oito**; e "os três primeiros / os quatro últimos" soma sete |
| E.0 | *"a função `mppt_global_sweep()` está declarada com corpo vazio"* | **falso, não existe**; nem há comando no protocolo |
| G.3 | orçamento da ISR por medir | **medido: 1.22%** |
| Parte H | previsões | ver 4.4 |

## 4.2 `guia_firmware_v3.md`

| Onde | Está | Passa a |
|---|---|---|
| Parte A, árvore | `test_mppt.c 9`, `test_supervisor.c 26` | `12`, `31` |
| Parte A | `Setenta e cinco verificações automáticas` | tabela da Parte 3.2 |
| Parte K | `T_SENSOR_MIN/MAX_C — por implementar` | **implementado** |
| Parte K | — | acrescentar `ADC_VREF_V`, `ADC_COUNTS`, `P_ZERO_W` |
| J.1 | `run_hitl.py — por escrever` | escrito |
| J.1 | `Os sete estímulos da matriz` | oito, quatro medidos |
| J.2, passo 5 | `Orçamento da ISR com o DWT` | **feito, 15 ago** |

## 4.3 `guia_estado_geral_v3.md`

| Onde | Está | Passa a |
|---|---|---|
| Diagrama, bloco 4 | `75 verificações automáticas, 6 ago` | `117, 15 ago` |
| Diagrama, bloco 5 | `planta escrita; falta o lançador` | lançador escrito, quatro estímulos medidos |

## 4.4 A Parte H do `guia_hitl_v4.md`, medida

| Teste | Critério previsto | **Medido** |
|---|---|---|
| Arranque a frio de Voc ao MPP | ~5.8 ms, sem estagnar | corrente na trama 1665; **estagnava, por duas razões** |
| η de tracking na manobra | ~99.7%, mínimo ~98% | **99.76%, pior instante 98.53%** |
| η de tracking no bordo de nuvem | ~96.7% com re-ancoragem, ~93.1% sem | **96.24% sem** |
| Assentamento a baixa irradiância | 10.1 a 20.8 ms, no limite | **custa 2.31 pontos sob a taxa do bordo de nuvem** |
| Handoff CV → CC | 14.00 A sem chattering | **por medir**, precisa de bateria descarregada |
| Regresso CC → CV | sem sobredisparo de windup | **por medir** |
| Sombreamento profundo | captura ~42% | por medir |

`[I]` A frase de rodapé da Parte H — *"desvios grandes destes valores apontam para efeitos
que o modelo médio não tem"* — confirmou-se no sentido inverso do esperado. O único desvio
grande é o bordo de nuvem, e é **favorável**.

---

# PARTE 5 — Decisões que mudaram

## 5.1 A re-ancoragem deixa de se justificar

O guia previa 93.1% sem e 96.7% com. **Sem re-ancoragem mede-se 96.24%.** O ganho é de meio
ponto percentual contra a complexidade de um mecanismo de deteção e reposição. Não passa
num critério de custo-benefício.

## 5.2 O (h) é bancada, não HITL

O guia põe o varrimento de duty na matriz do HITL, argumentando que sem ele *"uma
convergência para um máximo local é indistinguível de sucesso"*. **No HITL isso é falso:** o
`array.maximum_power()` varre a curva verdadeira e o `run_hitl.py` já regista a razão entre
a potência colhida e esse máximo. A distinção já está nos dados.

O varrimento por duty é indispensável **na bancada**, onde a curva é desconhecida. É lá que
pertence.

## 5.3 A malha CC não engata sob irradiância uniforme

O limite são 14 A. A 1000 W/m² e 25 °C o array dá 284 W, ou 11.8 A a 24 V; a −20 °C dá
324 W, ou 13.5 A. **A malha CC nunca engata com a bateria carregada.**

Os casos (f) e (g) correm-se com `v_batt_v` = 20 V, a 6S descarregada: 324 W a 20 V são
16.2 A. É um parâmetro do `PlantParams`, não um estímulo exagerado.

## 5.4 O caso (d) precisa de reformulação no guia

Tal como está — "baixa irradiância, MPP a 35 a 38 V" — não especifica o estímulo, e com uma
rampa de fração fixa o efeito não aparece. **A formulação correta é: a mesma taxa absoluta
de variação, a irradiâncias diferentes.**

---

# PARTE 6 — O que falta

| # | O quê | Precisa de |
|---|---|---|
| 1 | Casos (f) e (g) | `v_batt_v` = 20 V; uma tarde |
| 2 | **Revisão dos guias** | esta folha; **prioritário até 22 ago** |
| 3 | Caso (c), sombreamento | integrar o `pdu_shading` na planta |
| 4 | Decompor os 2.31 pontos do (d2) | piso a 50 W/m² em vez de 15 |
| 5 | Traduzir o `check_constants.py` | quatro secções ainda em português |
| 6 | Declarar a língua nos dois `.md` do `docs/` | uma linha em cada |
| 7 | Modelo do array duplicado | `check_constants.py` contra `pv_source.py` |

**Só o 2 está no caminho crítico.** O gate de 27 de agosto pede a malha CV a fechar contra o
modelo, e ela fecha com 99.99%.

---

# PARTE 7 — O que o dia ensinou

## 7.1 Observar, não inferir

**A referência do seguidor foi inferida três vezes e as três estavam erradas.** A terceira é
a mais instrutiva: o `v_ref` estava a oscilar com período de 200 tramas, e um amostrador de
400 em 400 bateu sempre na mesma fase e mostrou uma linha reta. A partir desse artefacto foi
construída uma explicação coerente e falsa.

**O que resolveu foi pôr a grandeza no fio.** É a mesma lição que o `constants_check.md` já
regista sobre constantes, aplicada a sinais.

## 7.2 As contagens dos guias não são fiáveis; os números são

Quatro erros de contagem num dia — 30 contra 31, 22 contra 24, sete estímulos contra oito, e
o `test_mppt` a subir de 9 para 12. **Nenhum resultado numérico falhou.** O `guia_hitl_v4`
D.1.3 tem oito valores independentes que coincidiram exatamente com o output.

A causa é sempre a mesma: contagens escritas antes de o ficheiro estar terminado, e nunca
revistas porque ninguém as consegue verificar sem refazer o trabalho.

## 7.3 Um teste que não expõe nada pode ser o teste, não o sistema

O caso (d) deu −0.05 pontos e parecia dizer que a lentidão da malha a baixa irradiância não
custa nada. **Custa 2.31 pontos.** O que faltava era um estímulo com velocidade absoluta
comparável.

**Um resultado nulo obriga a perguntar primeiro se o estímulo era suficiente.**

## 7.4 Não deixar o sistema num estado de que não se sai

O primeiro `bench.c` saltava para 170 MHz nos primeiros microssegundos e nunca descia, o que
deixava janela nula para o depurador. Recuperar exigiu *connect under reset* com SRST
afirmado, e até isso ser descoberto o Nucleo parecia inutilizado.

A correção não foi o comando de recuperação: foi **uma pausa de dois segundos antes de tocar
no relógio, e voltar a HSI16 depois de medir.**

É o mesmo princípio do `check_constants.py` a falhar em vez de mentir.
