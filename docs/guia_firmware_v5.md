# O firmware do PDU v1 — o que existe, porque é assim, e o que falta

**Versão:** 4, 15 de agosto de 2026. Substitui a v3 de 7 de agosto.

**Estado:** camada de lógica escrita, testada, **e agora exercitada contra a planta com firmware
real**. O orçamento de ciclos está medido no Nucleo. Falta o `hal_board.c` e os periféricos.

**O que mudou nesta versão, em três linhas.** O HITL correu pela primeira vez e **encontrou três
defeitos** que os testes automáticos não viam — um deles teria feito o UAV descolar sem colher nada.
As contagens de verificações passam de 75 para 126, contadas a 20 de agosto. E o orçamento da interrupção, que a v3 chamava
"a única incógnita de timing", está medido: **1.22% do período**.

Este documento descreve o que **existe**, explica **porque é assim** em cada decisão, e diz o que
falta. Escrevi-o para ser lido de fio a pavio por quem não tem o código à frente.

---

## Índice

| Parte | Assunto |
|---|---|
| **A** | O que existe, num quadro |
| **B** | A regra que estrutura tudo, e porquê |
| **C** | A HAL, e a decisão que torna o HITL possível |
| **D** | A malha de controlo |
| **E** | O seguidor de máxima potência |
| **F** | O supervisor |
| **G** | O protocolo do HITL |
| **H** | Os erros da v1, e o que os revelou |
| **I** | **O que o HITL encontrou** |
| **J** | O que falta, e por que ordem |
| **K** | As constantes, com proveniência |
| **L** | O que ainda não está verificado |

---

# PARTE A — O que existe

```
firmware/
├── include/
│   ├── params.h            todas as constantes, com proveniência
│   ├── hal.h               o contrato com o hardware
│   ├── control.h           malha CV + CC
│   ├── mppt.h              seguidor
│   ├── supervisor.h        máquina de estados
│   └── hitl_protocol.h     formato das tramas
├── src/
│   ├── main.c              junta as três camadas
│   ├── control.c
│   ├── mppt.c
│   ├── supervisor.c
│   └── hal/hal_hitl.c      implementação no PC
├── test/
│   ├── test_shared_constants.py   10 constantes contra o modelo Python
│   ├── test_control.c             11 verificações
│   ├── test_mppt.c                12 verificações
│   └── test_supervisor.c          31 verificações
└── Makefile                compilação para o PC
```

Mais, do lado Python, em `src/hitl/`: `protocol.py`, `pv_source.py`, `hitl_plant.py`,
`run_hitl.py`, `stimuli.py`, e os respetivos testes.

E `bench/`, que mede o orçamento de ciclos no Nucleo sem HAL da ST.

## A.1 As 126 verificações, discriminadas

A v3 dizia "setenta e cinco verificações automáticas" e mais nada. **Esse formato é a razão de terem
aparecido quatro erros de contagem nos guias:** um agregado não se consegue verificar sem refazer a
soma toda, portanto ninguém o verifica, portanto envelhece em silêncio.

| Ficheiro | Verificações | O que cobre |
|---|---|---|
| `test_control.c` | 11 | sinal, ganho do integrador, limite inferior, seletor, notch |
| `test_mppt.c` | 12 | priming, convergência, dither, limites, potência nula, planalto |
| `test_supervisor.c` | 31 | arranque, PGOOD, deteção de painel, faltas, derating, sensor |
| `test_protocol.py` | 13 | enquadramento, sequência, máquina de estados, corrupção |
| `test_pv_source.py` | 16 | datasheet a STC, ida e volta, temperatura, irradiância |
| `test_hitl_plant.py` | 33 | balanços, conservação, pico, convergência, térmica, **comparador, polos** |
| **Subtotal** | **116** | |
| `test_shared_constants.py` | 10 constantes | o `params.h` contra o modelo Python |
| **Total** | **126** | |

**Os 75 da v3 decompõem-se em 11 + 9 + 26 + 13 + 16 = 75**, exato. Excluíam deliberadamente as
constantes partilhadas e foram escritos antes de a planta existir.

---

# PARTE B — A regra que estrutura tudo

## B.1 A HAL primeiro, e a razão não é elegância

A camada de abstração de hardware foi escrita antes de qualquer lógica. **É a condição de
possibilidade do projeto todo**, e vale a pena perceber porquê antes de mais nada.

**O problema, posto de forma simples.** O entregável central desta coluna é a *eficiência de
tracking*: quão bem o algoritmo se agarra ao ponto de máxima potência do painel enquanto a
irradiância muda. Para o medir precisas de comparar corridas em condições **exatamente
repetíveis** — se a condição mudar entre ensaios, a diferença que medes pode ser da condição e não
do algoritmo.

**Ao ar livre isso é impossível.** O sol muda entre ensaios, e não há forma de o repor.

A tese do Técnico Solar Boat, que fez precisamente este trabalho em 2021, admite na secção 6.2 que
por essa razão não conseguiu comparar algoritmos de forma válida. Testou três ao ar livre em dias
diferentes e só conseguiu concluir que funcionam. **Não é falta de rigor da parte deles — é a
consequência inevitável de medir contra um sol que não se controla.**

**A solução é substituir a planta física por um modelo.** Mas só é possível se o código de controlo
não souber contra o que está a correr. Se a malha CV tiver `adc_raw[3] * 0.0476f` lá dentro,
abstrair depois significa reescrever a lógica — e a lógica reescrita já não é a mesma que testaste.

## B.2 As quatro camadas, e porquê quatro

```
┌─────────────────────────────────────────────────┐
│  SUPERVISÃO      estados, faults, térmica       │  ← 10 Hz, ciclo principal
├─────────────────────────────────────────────────┤
│  MPPT            P&O, referência de V_pv        │  ← 100 Hz
├─────────────────────────────────────────────────┤
│  CONTROLO        CV + notch, CC, min(), capping │  ← 10 kHz, interrupção
├─────────────────────────────────────────────────┤
│  HAL             leituras, duty, tick, faults   │  ← placa | HITL
└─────────────────────────────────────────────────┘
```

**As cadências não são arbitrárias, e cada uma tem uma justificação física.**

A **malha de controlo a 10 kHz** tem de ser rápida o suficiente para rejeitar perturbações da
planta. A ressonância LC do conversor está a 1040 Hz, e uma malha que corra a menos de cerca de dez
vezes isso não consegue atuar sobre ela.

O **seguidor a 100 Hz** tem de ser lento comparado com a malha, porque cada perturbação que ele faz
precisa de tempo para a malha assentar antes de a potência ser medida. Se perturbasse depressa
demais, mediria a resposta transitória em vez do novo ponto de equilíbrio, e decidiria com base em
ruído.

O **supervisor a 10 Hz** só toma decisões de política — arrancar, parar, rearmar depois de uma
falta. Nenhuma delas precisa de resolução melhor do que décimos de segundo.

**Só a camada de baixo tem duas implementações.** As três de cima compilam sem alteração nos dois
modos. Se alguma vez precisares de um `#ifdef` acima da HAL, a HAL está mal desenhada.

## B.3 A regra que daí decorre

**Um módulo não deve precisar de infraestrutura para ser testado.** Isto parece uma preferência de
estilo e não é: é o que determina se um defeito é apanhado em segundos ou em semanas.

Foi por isso que:

- o `mppt_step()` **recebe** a potência em vez de a calcular — assim testa-se contra uma curva
  sintética, sem precisar de sensores, planta ou conversor
- o `supervisor_step()` **não chama a HAL** — devolve estado e o chamador age, portanto a política
  de faltas testa-se no PC sem hardware nenhum
- o `control_step()` **não escreve o duty** — devolve-o, e quem o escreve é outro
- o supervisor **conta chamadas** em vez de ler um relógio

O resultado mede-se: o seguidor e o supervisor estão cobertos a sério, e a malha de controlo só
parcialmente — não por descuido, mas porque a malha precisa de uma planta que reaja, e essa é a
função do HITL.

`[F]` **E a Parte I mostra o preço de o limite estar aí.** Os três defeitos que o HITL encontrou são
todos **de interação entre módulos**, e nenhum era detetável por um teste de módulo, por melhor que
fosse.

---

# PARTE C — A HAL

## C.1 O contrato

```c
typedef struct {
    float v_pv, i_pv, v_bus, i_out, t_ind;
} hal_meas_t;

void  hal_read_all(hal_meas_t *m);
void  hal_write_duty(float d);
void  hal_pwm_enable(void);
void  hal_pwm_disable(void);
void  hal_precharge_bootstrap(void);
void  hal_wait_tick(void);
bool  hal_fault_active(void);
void  hal_fault_clear(void);
bool  hal_pgood(void);
uint32_t hal_micros(void);
void  hal_led_heartbeat(bool on);
void  hal_led_fault(bool on);
void  hal_log(const uint8_t *buf, size_t n);
```

## C.2 As duas decisões que estão escondidas aqui

### Uma leitura, não cinco

Podia haver `hal_read_v_pv()`, `hal_read_i_pv()`, e assim por diante. **Seria pior, e a razão é
subtil.**

A lei de controlo **divide e compara estas grandezas entre si.** O limite inferior de duty é
`v_bus / v_pv`; a potência é `v_pv × i_pv`. Se cada leitura vier de um instante diferente, estás a
dividir uma tensão de agora por uma de há cinquenta microssegundos — e o resultado não corresponde a
nenhum instante real.

Um único `hal_read_all()` torna isso impossível por construção. **Não é possível usar mal.**

**E há uma segunda camada nesta decisão.** Na placa, a conversão é disparada pelo temporizador de
comutação **a meio do tempo de condução**. Porquê aí? Porque a corrente no indutor não é constante
— sobe enquanto o high-side conduz e desce enquanto o low-side conduz, num triângulo de **2.55 A
pico a pico**. O valor médio ocorre a meio da rampa.

Não há filtro, e não pode haver: o mesmo nó alimenta o comparador de proteção, que tem de ver o pico
real para disparar a tempo. **Amostrar noutro sítio põe cerca de 9% de erro aleatório em toda a
leitura de corrente**, e nenhum número do relatório valeria nada.

### O `hal_wait_tick()`, que é a decisão de arquitetura mais importante do projeto

Na placa bloqueia num temporizador. **No HITL bloqueia à espera de uma trama.**

Essa diferença de uma linha muda a natureza do sistema. Põe as duas pontas em **passo travado**: o
modelo avança um passo e envia, o firmware responde, o modelo avança outro. **Não há relógio de
parede envolvido em lado nenhum.**

**Consequência 1: a taxa da ligação deixa de afetar a fidelidade.** Uma corrida a 115200 baud dá
exatamente os mesmos números que uma a 2 Mbaud; só demora mais. Isto é mais forte do que "tempo
escalado" — não há escala, há ausência de tempo.

O erro comum é tentar tempo real. A 10 kHz de cadência isso exigiria umas 2.4 Mbaud sustentadas nos
dois sentidos, falharia, e concluir-se-ia que o método não presta.

**Consequência 2: em contrapartida, o HITL não diz nada sobre timing.** Não diz, e não é para isso
que serve. O orçamento da interrupção mede-se na placa com o contador de ciclos — ver a Parte L,
item 3, que passou de "por medir" a medido.

**Consequência 3, e é a que morde na prática: segundos simulados custam tramas.** O supervisor corre
a 10 Hz contra um período de controlo de 100 µs, portanto **atua uma vez em cada mil tramas**. Os 5 s
de deteção de painel ausente levam **cinquenta mil**.

`[F]` Isto foi descoberto da pior maneira: os primeiros testes do protocolo enviavam 400 tramas, que
é menos de um intervalo do supervisor, e portanto o conversor nunca arrancou. O teste de deteção de
escuridão **passou por nunca ter havido nada a parar.**

## C.3 Um aviso sobre o `hal_micros()`

Devolve `uint32_t` em microssegundos, portanto **transborda de 71.6 em 71.6 minutos**. Um voo de
oito horas atravessa isso seis vezes.

Serve para medir intervalos curtos, sobretudo o orçamento da interrupção, onde o transbordo não pode
cair dentro da medição. **Qualquer coisa que conte segundos tem de contar as próprias chamadas a uma
cadência conhecida**, como o supervisor faz, em vez de subtrair dois destes valores.

---

# PARTE D — A malha de controlo

## D.1 A arquitetura, e como difere da literatura

**O arranjo.** O seguidor impõe uma **referência de tensão do painel**; a malha CV segura-a; a malha
CC sobrepõe-se quando o limite de corrente morde. **Ganha quem pedir menos duty.**

**Porque é que isto difere do comum.** Na maior parte das implementações — e na tese do TSB — o
seguidor perturba o **duty** diretamente. É mais simples: uma malha a menos.

O custo dessa simplicidade é que **todas as perturbações passam a ser resolvidas pelo seguidor**, e
o seguidor atua de 10 em 10 ms. Uma nuvem que mude a irradiância em 5% por 10 ms tem de ser
percorrida passo a passo.

Com uma referência de tensão, a perturbação é rejeitada pela **malha CV**, que corre cem vezes mais
depressa. O seguidor só tem de encontrar o novo ponto ótimo, não de o perseguir.

`[F]` **Medido a 15 de agosto:** no bordo de nuvem a 5% por 10 ms, a eficiência de tracking é de
**96.24%**. Compara com os ~3.5% de perda que o Hohm-Ropp mediu em campo real parcialmente nublado —
o mesmo número, por caminhos independentes.

## D.2 O sinal, que é onde toda a gente se engana

Esta é a parte do controlo do conversor que dá mais erros, e vale a pena perceber a física antes da
fórmula.

**Qual é o efeito de aumentar o duty?** O duty é a fração do período em que o high-side conduz.
Aumentá-lo faz o conversor puxar mais corrente do painel. E o painel, ao dar mais corrente, **desce
de tensão** — é a curva I-V a andar para a direita, na direção do curto-circuito.

Portanto: **mais duty faz descer o `V_pv`.** O ganho da planta é negativo, `P(0) < 0`.

**A consequência para o código.** Se o `V_pv` está abaixo da referência e o queres subir, tens de
**baixar** o duty. Isso inverte-se escrevendo o erro ao contrário do habitual:

```c
const float e_v = m->v_pv - v_pv_ref;      /* medido menos referência */
s->integ_cv += KI_CV_PER_CYCLE * e_v;      /* e o integrador SOMA */
```

Repara que é `medido − referência`, não `referência − medido`. **Se o sinal estiver ao contrário, o
ponto de operação corre para `Voc` em milissegundos e parece uma avaria de hardware.** É a primeira
coisa a verificar se o bring-up correr mal, e está coberto por teste.

## D.3 O integrador

```
  d[n] = d[n-1] + KI · Td · e[n]
```

**Porquê um integrador puro, sem termo proporcional?** Porque o objetivo é erro estacionário nulo:
queres que o `V_pv` chegue exatamente à referência e lá fique. Um integrador garante isso — enquanto
houver erro, ele continua a acumular. Um proporcional puro deixaria erro permanente.

Com `KI_CV = 6.54422` e `Td = 100 µs`, o incremento é `6.5442e-4` de duty por volt de erro por
ciclo. **Verificado por teste contra o valor que o modelo em frequência produziu.**

## D.4 O notch, e a armadilha da discretização

**O que é um notch e porque existe aqui.** O conversor tem uma ressonância LC — o indutor e o
condensador de entrada formam um circuito que oscila naturalmente a **1040 Hz**. Se a malha de
controlo tiver ganho suficiente nessa frequência, pode excitá-la e o sistema oscila.

Um notch é um filtro que **corta uma banda estreita** e deixa passar o resto. Posto em série com o
integrador, tira ganho exatamente à frequência de ressonância e deixa tudo o resto intacto.

```
             s² + 2·ζz·ω0·s + ω0²
  N(s) = ───────────────────────────      f0 = 1040 Hz, ζz = 0.010, ζp = 0.20
             s² + 2·ζp·ω0·s + ω0²
```

**Em série com o integrador.** A v1 dizia paralelo e estava errada — ver Parte H.

### A armadilha: a pré-distorção não é opcional

**Discretizar significa converter esta expressão em tempo contínuo para uma que corra a cada 100 µs.**
O método habitual chama-se transformação bilinear, ou Tustin.

**Tustin distorce as frequências.** Uma frequência `f` no contínuo aparece noutro sítio no discreto,
e o desvio cresce com `f / f_amostragem`. A 10 kHz de amostragem e 1040 Hz de alvo, a distorção é de
cerca de **4%**, o que poria o nulo a **1080 Hz em vez de 1040**.

**Isso seria irrelevante num notch largo. Este não é largo.** A largura de banda de um notch é da
ordem de `2·ζz·f0`, e com `ζz = 0.010` isso são **21 Hz**.

Um desvio de 40 Hz é quase o dobro da largura total. **Falha o alvo por completo** — implementarias
uma secção de segundo grau que consome ciclos a cada período e não corta nada.

A pré-distorção corrige isto: escolhe-se a frequência no contínuo de modo que, depois da distorção,
caia onde se quer.

**Verificado:** o teste varre o filtro discreto de 900 a 1200 Hz e confirma o nulo a 1040 Hz com
26 dB. Sem pré-distorção, a 1080 Hz a atenuação seria de 13.75 dB, ou seja metade, no sítio errado.

`[I]` Nota de âmbito: o guia de controlo classifica o notch como **segurança, não necessidade** — a
margem sem ele já é de 8.4 dB. Se alguma vez der problemas, correr sem ele é decisão legítima.

## D.5 A malha CC

`KI_CC = 9.66399`, derivado com a mesma convenção da CV: `ω_c / |∂i_L/∂d|` a 500 Hz, onde
`|∂i_L/∂d| = V_pv/(ω_c·L) = 325 A` por unidade de duty.

**Porque é que este número importa mais do que parece.** A intuição diz que um ganho pequeno é a
escolha prudente: responde devagar, não oscila. **Aqui é o contrário.**

O guia de controlo estabelece que abaixo de um limiar entre 0.3 e 1.0 o **arranque a frio estagna**,
independentemente da política de anti-windup. Um ganho pequeno demais não é lento — é incapaz. Os
9.66 ficam uma década acima do limiar.

`[F]` **O teste (e) do HITL correu a 15 de agosto e o `KI_CC` não foi contrariado.** O que a corrida
encontrou foram dois defeitos noutro sítio (Parte I).

## D.6 O seletor, o capping e os limites

```c
float d = d_cv < d_cc ? d_cv : d_cc;

s->d_min = m->v_bus / m->v_pv + D_MIN_MARGIN;    /* margem ZERO, ver D.6.1 */
d = clampf(d, s->d_min, D_MAX);

const float ceiling = d + AW_MARGIN;             /* teto, não reconstrução */
if (s->integ_cv > ceiling) s->integ_cv = ceiling;
if (s->integ_cc > ceiling) s->integ_cc = ceiling;
```

### O seletor de mínimo

**Duas malhas, um atuador.** A CV quer segurar a tensão; a CC quer segurar a corrente. Só uma pode
comandar o duty.

**Ganha quem pedir menos.** A lógica física: pedir menos duty é ser mais conservador — menos
corrente, menos potência. Se a CC acha que é preciso baixar o duty para não passar dos 14 A, essa
opinião deve prevalecer sobre a da CV, que só olha para a tensão.

### O anti-windup, e porque é teto e não reconstrução

**O problema do windup.** Enquanto uma malha não está a comandar, o seu integrador continua a
integrar contra um erro que não pode corrigir. Cresce sem limite. Quando essa malha finalmente ganha
a seleção, o integrador está num valor absurdo e o duty salta.

**A solução habitual chama-se reconstrução bumpless:** força-se o integrador da malha inativa a
valer exatamente o que foi aplicado, de modo que a transição seja suave.

`[F]` **Foi tentado e falha aqui.** O guia de controlo tem o traçado ciclo a ciclo: com bumpless as
duas malhas alternam a cada ciclo, nenhuma acumula, e o arranque a frio estagna aquém do ponto de
máxima potência.

**A alternativa é um teto**: limitar o integrador a pouco acima do que foi aplicado, em vez de o
forçar a igualá-lo. A margem foi varrida de 0.0 a 0.5 com resultado idêntico — **não é o ingrediente
ativo**, o teto é.

`[F]` **Medido a 15 de agosto, e o teto funciona.** No teste de libertação do limite de corrente,
depois de a malha CC ter dominado durante um segundo, o regresso da CV produz **0.280 A acima do
permanente**, ou 5%. Sem anti-windup nenhum, o integrador da CV estaria dezenas de pontos de duty
acima do necessário.

`[I]` **Mas o teto tem um custo que só apareceu agora, e vale registá-lo.** O integrador da malha
inativa fica estacionado um `AW_MARGIN` acima do duty aplicado, e para ganhar a seleção tem de
desenrolar esse `AW_MARGIN` inteiro a uma taxa proporcional ao erro. Com um erro de corrente pequeno
isso demora: medido, **349 ciclos com um degrau e 4036 com uma rampa.**

**Não é falha, e o motivo é importante:** durante esse tempo a corrente já está regulada pela malha
CV, que por acaso deste ponto de operação comanda quase o mesmo. Ver a Parte I.

### O `d_min`, que é mais delicado do que parece

**O que é.** O limite inferior de duty é `V_bus / V_pv`, e nesse ponto a corrente do indutor é
exatamente zero: `d·V_pv = V_bus` significa que a tensão média aos terminais do indutor é nula.

**Porque é que descer abaixo dele é perigoso.** Se `d < V_bus/V_pv`, a tensão média inverte, a
corrente do indutor inverte, e **a bateria começa a injetar energia no painel**.

**E o firmware não veria.** Os INA240 têm a referência à massa, portanto só medem corrente positiva.
Uma corrente inversa **satura a leitura a zero**. O firmware fica cego para uma condição perigosa —
não vê corrente, portanto pensa que não há corrente.

**E o aperto é real.** No ponto de operação nominal `V_bus/V_pv = 24/48.42 = 0.4957` e o duty de
operação é 0.5012. **Meio ponto percentual separa o repouso do funcionamento nominal.** A 100 W/m² a
diferença é de apenas 0.00056.

Por isso o `d_min` é calculado a cada ciclo a partir das medições — move-se com as duas — e **os dois
integradores saturam contra ele** e não só contra o `D_MAX`. O windup contra o limite inferior é
igualmente real e menos óbvio.

## D.6.1 A margem tem de ser zero, e a v2 tinha 0.01

Esta secção regista um defeito encontrado a 7 de agosto de 2026.

`[F]` **Um limite em `V_bus/V_pv + margem` não é um limite, é um comando.**

Porquê: em regime permanente `i_L = (d·V_pv − V_bus)/R_L`. Se `d` for forçado a `V_bus/V_pv + m`,
substituindo dá `i_L = m·V_pv/R_L`. **A margem converte-se diretamente em corrente**, com um fator
de `V_pv/R_L` que é da ordem de 2000.

| `V_pv` | Corrente comandada | |
|---|---|---|
| 35 V | 15.2 A | acima do limite de 14 A |
| 48 V | 20.8 A | acima do limite |
| 58 V | 25.1 A | **acima do trip de 22 A** |
| 64 V | 27.7 A | **acima do trip** |

E o limite é aplicado **depois** do seletor de mínimo, portanto sobrepõe-se à malha CC. A malha que
existe para limitar a corrente é passada por cima pelo clamp.

**E há realimentação positiva.** O `d_min` depende do `V_pv`, e subir o duty faz descer o `V_pv`, o
que sobe o `d_min`, o que sobe o duty. Traçado a 1000 W/m²: o `V_pv` colapsa de 57.3 para 26.8 V em
**10 ms**, o duty satura no `D_MAX`, e fica lá. **A malha CV nunca chega a ter controlo**, e a
captura fica em 58.7% — a qualquer `KI_CC`, de 0.01 a 100.

**Pior: a margem provoca aquilo que existe para impedir.** Quando o `d_min` ultrapassa o `D_MAX` o
clamp satura em 0.90, e a corrente inverte abaixo de `V_bus/0.90 = 26.67 V`.

**Uma margem fixa não pode funcionar.** Tem de ser maior que o ruído e menor que
`R_L·i_L,MPP/V_pv`, e esse limite superior depende da irradiância: 0.00564 a 1000 W/m² e 0.00056 a
100. A quantização do ADC move o `d_min` em 0.00038 por bit. **A margem admissível a baixa
irradiância é uma vez e meia o passo de quantização. O intervalo está vazio.**

**A correção é margem zero**, verificada com `R_L` de 21.6 a 26.0 mΩ, `V_bus` de 20.0 a 25.2 V,
irradiância de 50 a 1000 W/m², e ruído até 30 LSB: **100% de captura em todos, sem corrente inversa
em nenhum.**

**E o limite continua necessário.** Sem ele, o pico de corrente no arranque é de **59.2 A** contra
12.5 A com ele. **Não era o limite que estava errado, era a margem.**

Detalhe completo em `docs/cold_start_analysis.md`.

---

# PARTE E — O seguidor

## E.1 O algoritmo, e a ideia por trás dele

**Perturbar e observar.** O painel tem uma curva de potência com um único máximo. Não sabes onde
está, e ele move-se com a irradiância e a temperatura. Como o encontras?

Dás um passo numa direção e vês se a potência melhorou. Se melhorou, dás outro na mesma direção. Se
piorou, inverte. **É subir uma colina de olhos fechados, sentindo o declive com o pé.**

```c
if (p_now <= s->p_prev) {
    s->direction = -s->direction;
}
s->v_ref = clampf(s->v_ref + s->direction * MPPT_STEP_V,
                  V_REF_MIN_V, V_REF_MAX_V);
```

`Ta = 10 ms`, passo de 0.25 V, que é 0.39% do `Voc` — dentro da guideline habitual de menos de 1%.

**Porque um passo pequeno.** Em regime permanente o algoritmo nunca fica parado: oscila em torno do
pico, porque cada passo faz a potência piorar e inverte. Essa oscilação chama-se *dither*, e a
energia perdida nela é proporcional ao quadrado do passo. Um passo grande converge depressa e perde
mais em regime; um passo pequeno é o contrário.

`[F]` **Medido:** o dither em regime é de **dois passos**, centrado no pico, e a eficiência de
tracking assente é **99.99%**.

## E.2 A primeira chamada não age

Não há nada com que comparar. Registar a potência sem mexer custa um período e evita um passo dado
sem qualquer evidência.

## E.3 A limitação do planalto, e a correção de 15 de agosto

`[F]` **Num planalto de potência, o P&O prende-se.**

A condição `p_now <= p_prev` é verdadeira quando são **iguais**, portanto a direção inverte a cada
passo e a referência oscila entre dois pontos sem nunca avançar.

**A escolha de `<=` em vez de `<` é deliberada.** Perto do pico é o comportamento certo: produz um
dither estreito em vez de deriva. **Longe do pico, num planalto, é uma armadilha.** E as duas
situações são **indistinguíveis** pela informação que o P&O tem.

### E.3.1 O caso de potência nula foi corrigido; o planalto real não

`[F]` **Correção de 15 de agosto**, encontrada pelo HITL.

Há uma situação onde o empate não significa "estás no máximo" mas sim "não há informação nenhuma":
**quando o array não está a dar nada.** No circuito aberto, o limite inferior de duty segura
`d·V_pv = V_bus` e a corrente é exatamente zero — portanto a potência é zero dos dois lados de
qualquer perturbação.

```c
if (p_now > P_ZERO_W || s->p_prev > P_ZERO_W) {
    if (p_now <= s->p_prev) {
        s->direction = -s->direction;
    }
}
```

**Abaixo de `P_ZERO_W` o sentido mantém-se**, e o seguidor caminha na direção que o `mppt_init`
pretende — para baixo, a partir do circuito aberto.

**`P_ZERO_W` é derivado, não escolhido:** dois LSB de corrente do ADC à tensão do barramento, ou
**0.155 W**. Abaixo disso, "potência" é indistinguível de zero para o instrumento que a mede.

`[I]` **A limitação do planalto real continua aberta e a distinção importa.** Ao amanhecer o array
dá alguns watts — muito acima de `P_ZERO_W` — e aí a inversão no empate mantém-se e a referência
fica presa. O `test_mppt.c` passou a ter um teste para cada uma das duas situações, e o segundo
está lá precisamente para não deixar esquecer que fica por resolver.

## E.4 A semente, corrigida a 15 de agosto

`[F]` **O `main.c` semeava a referência com `V_REF_MAX_V`, e isso era um defeito grave.**

Ver a Parte I. A correção: semear com o `V_pv` medido menos um passo, que é o `Voc` verdadeiro no
instante em que o andar liga.

---

# PARTE F — O supervisor

## F.1 Os estados

```
      ┌──────┐  painel + PGOOD     ┌──────────┐
      │ STOP ├────────────────────►│ PRECHARGE│
      └──▲───┘                     └────┬─────┘
         │                              │
         │ painel ausente 5 s           ▼
         │                         ┌──────────┐
         │                         │ RUNNING  │
         │        ┌────────┐       └────┬─────┘
         └────────┤ FAULT  │◄───────────┘
                  └────────┘  retry com cooldown, latch após 5
```

**Porque existe o PRECHARGE.** O driver do high-side é alimentado por um condensador de bootstrap
que só carrega enquanto o low-side conduz. Se o high-side fosse comandado antes de o condensador
estar carregado, o driver não teria tensão para o ligar corretamente.

O PRECHARGE são alguns períodos de comutação só com o low-side. A constante de tempo é de dezenas de
nanossegundos, portanto o intervalo é generoso por ordens de grandeza. **A fase existe porque
esquecê-la por completo é a falha realista, não porque a duração seja delicada.**

## F.2 Tempo contado, não medido

**O supervisor não lê relógio nenhum.** Conta as próprias chamadas a uma cadência conhecida de
10 Hz, e os intervalos são contagens derivadas do `params.h`.

**A razão principal é o transbordo do `hal_micros()`** aos 71.6 minutos, que um voo de oito horas
atravessa seis vezes. Subtrair dois valores que transbordaram dá um intervalo negativo ou absurdo, e
o defeito só aparece depois de setenta minutos de voo. **Um `uint32_t` a contar chamadas a 10 Hz
dura treze anos.**

**O custo, declarado:** os intervalos esticam se o ciclo principal atrasar. Os 5 s de deteção de
painel tornam-se 6 se o ciclo correr a 8 Hz. **Nenhum intervalo aqui é sensível a isso** — são todos
limiares de "há bastante tempo que isto se mantém", com tolerância de dezenas de por cento.

## F.3 A deteção de painel exige as duas condições

**Porque não basta a tensão.** À noite, o díodo de corpo do Q1 conduz da bateria para o condensador
de entrada e segura o `VIN` perto de **23 V, acima do UVLO de 18 V**. Ou seja, **de noite o
firmware continua a ver tensão de entrada.**

Tensão baixa sozinha também não chega: uma nuvem carregada baixa a tensão sem que seja noite.

**Tem de ser tensão abaixo de 30 V *e* corrente abaixo de 0.1 A, sustentado durante 5 s.** Está
coberto por três testes: tensão baixa com corrente não é noite, corrente nula em circuito aberto não
é noite, e não pára antes do tempo.

## F.4 Duas decisões que se tomaram a escrever

**Sobretemperatura é falha, não derate a zero.** Se o limite descesse a zero e ficasse por aí, a
malha continuava a correr com o andar a comutar e corrente nula, indefinidamente — a dissipar por
comutação sem entregar nada. Levar ao `SUP_FAULT` desliga o PWM.

**O orçamento de tentativas repõe-se ao arrancar limpo**, não por sessão. Uma falha de manhã não
deve encurtar a margem à tarde. Se fossem vitalícias, cinco eventos isolados ao longo de um voo de
oito horas travavam a placa sem haver avaria nenhuma.

**Mas uma falha que não limpa continua a latchar.** Trip repetido a alta cadência é a assinatura de
hardware avariado, e re-armar contra hardware avariado destrói componentes. **Prefere-se uma placa
parada a uma placa a tentar.**

## F.4.1 O estado STOP, e quanto custa

**Porque existe:** de noite a cadeia auxiliar fica acordada a consumir da bateria, pela razão de
F.3. Sem um estado dormente, a placa passa a noite ligada sem fazer nada.

`[F]` **Estimado a 7 de agosto** a partir das correntes de repouso dos datasheets:

| Cenário | Potência | Por noite (13 h) | Em 7 noites |
|---|---|---|---|
| **Sem STOP**, micro em RUN | 256 mW | 3.33 Wh | **23.3 Wh** |
| **Com STOP**, micro dormente e INA desligados | 51 mW | 0.67 Wh | **4.7 Wh** |
| Ideal, LM5164 em shutdown | 1 mW | 0.01 Wh | 0.1 Wh |

`[F]` **Sem STOP nenhum, a placa gasta 23 Wh em sete noites, ou 0.38% da colheita.** Contra um
défice de 1389 Wh e uma dispersão inter-anual de 1699 Wh, **é ruído.**

**Consequência para o âmbito:** o STOP vale a pena porque é barato e é boa prática, **mas não é uma
otimização de energia** — é higiene.

E o que domina não são os divisores nem os reguladores: **é o micro em RUN**, com 183 dos 256 mW.

## F.5 Os limiares térmicos, validados contra os datasheets

`[F]` **Confirmados a 7 de agosto.** Os 90 e 110 °C eram um ponto de partida e resistiram à
verificação, ao contrário do `D_MIN_MARGIN`.

| Componente | Limite | Fonte |
|---|---|---|
| Indutor WE-HCFT 7443783533470 | **125 °C** de operação | datasheet, rev. 002.000 |
| MOSFET ISC027N10NM6 | 175 °C de junção | datasheet OptiMOS 6 |

**O indutor é o constrangimento, e é onde o NTC está colado.**

Subida de temperatura, com `I_R = 19.3 A` a `ΔT = 50 K`, escalando com o quadrado da corrente:

| Corrente | Subida |
|---|---|
| 11.7 A, MPP a 1000 W/m² | 18.4 K |
| **14 A, limite** | **26.3 K** |
| 22 A, trip | 65.0 K |

**A política é estável**, verificada resolvendo o ponto fixo `T = T_amb + 50·(I/19.3)²` com
`I = 14·(110−T)/20`. **Converge sem oscilar em toda a gama testada**, e a margem ao limite de 125 °C
nunca desce de 15 K.

## F.6 O modo de falha do sensor — implementado a 15 de agosto

`[F]` **A v3 registava isto como "por implementar". Está feito.**

| Condição | Tensão no ADC | Temperatura aparente | Consequência sem tratamento |
|---|---|---|---|
| 25 °C, normal | 1.650 V | 25 °C | — |
| **NTC em curto** | ~0 V | **630 °C** | **falha permanente após 5 tentativas** |
| **Pista aberta** | ~3.3 V | **−95 °C** | **nenhuma proteção, em silêncio** |

Um curto ou uma solda fria **imobiliza o conversor**; uma pista partida **desliga a proteção sem
dizer nada**. Nenhum dos dois é aceitável, e são os dois plausíveis num componente colado a um
indutor que vibra.

**A correção é uma banda de plausibilidade, e a ação certa não é falhar:**

```c
#define T_SENSOR_MIN_C          -40.0f
#define T_SENSOR_MAX_C          150.0f
```

**Fora da banda o limite fica no nominal e levanta-se uma flag, em vez de derate.** O raciocínio: a
14 A o indutor sobe 26 K, portanto mesmo uma fuselagem selada ao sol a 60 °C ambiente deixa 29 K de
margem ao limite de 125 °C. **O projeto não sobreaquece à corrente nominal**, e o sensor protege
contra condições anormais e não contra as normais. Derate por avaria de sensor gastaria energia real
a proteger contra o que não pode acontecer.

**E a flag chega ao PC.** O `HITL_FLAG_T_SENSOR_BAD` foi acrescentado ao protocolo a 15 de agosto,
porque **uma proteção desligada tem de ser visível no registo** — senão descobre-se em outubro que os
ensaios térmicos correram sem sensor.

---

# PARTE G — O protocolo do HITL

## G.1 A forma, atualizada a 15 de agosto

```
Modelo → firmware (26 bytes)        Firmware → modelo (22 bytes)
┌──────────────────────┐            ┌──────────────────────┐
│ magic   uint16 0x5A5A│            │ magic   uint16 0xA5A5│
│ seq     uint16       │            │ seq     uint16       │
│ v_pv    float32      │            │ duty    float32      │
│ i_pv    float32      │            │ v_ref   float32   NOVO│
│ v_bus   float32      │            │ i_limit float32   NOVO│
│ i_out   float32      │            │ phase   uint8        │
│ t_ind   float32      │            │ flags   uint8        │
│ crc     uint16       │            │ isr_cyc uint16       │
└──────────────────────┘            │ crc     uint16       │
                                    └──────────────────────┘
```

**Binário, não texto.** Serializar floats por decimal introduz arredondamento que se parece
exatamente com um erro de controlo, e caçar um desses custa mais do que o formato alguma vez poupa.

## G.2 Porque é que cada campo está lá

**O `seq`** apanha dessincronização. Se as duas pontas saírem de passo, sem número de sequência isso
manifesta-se como "o controlo está estranho" e perde-se um dia a procurar no sítio errado.

**O `crc`** apanha erros de enquadramento, que de outra forma aparecem como medições implausíveis.
Uma trama com checksum errado é **saltada, não respondida** — responder poria no registo um número
de sequência que nunca chegou.

**O `v_ref` e o `i_limit`, acrescentados a 15 de agosto.** São as duas entradas do `control_step` que
o modelo não via, portanto toda a leitura de uma corrida **inferia a referência** a partir da tensão
a que a planta assentava.

`[F]` **Essa inferência falhou três vezes num só dia.** A mais instrutiva: a referência estava a
oscilar entre dois pontos com período de 200 tramas, e um amostrador de 400 em 400 bateu sempre na
mesma fase e mostrou uma linha reta. A partir desse artefacto construiu-se uma explicação coerente e
falsa.

`[I]` **A lição é geral: observar, não inferir.** É a mesma que o `constants_check.md` regista sobre
constantes, aplicada a sinais.

## G.3 As flags

| Bit | Flag | Existe porque |
|---|---|---|
| 0 | `cc_active` | diz **qual malha detém o duty** — ver o aviso abaixo |
| 1 | `fault` | fase do supervisor |
| 2 | `latched` | orçamento esgotado |
| 3 | `at_d_min` | num arranque a frio o duty cola-se ao limite inferior durante milhares de ciclos, e **sem a flag um traço de duty constante não se distingue de uma malha satisfeita** |
| 4 | `at_d_max` | idem, no limite superior |
| 5 | `t_sensor_bad` | **novo**, ver F.6 |
| 6 | `pwm_on` | **novo**, ver a Parte I |

`[I]` **Aviso sobre a `cc_active`: não é métrica de regulação.** Marca `d_cc ≤ d_cv`, ou seja quem
detém o duty. Medido a 15 de agosto: a corrente ficou regulada dentro de 2% do limite em **7.8 ms**,
e a flag só acendeu aos **34.9 ms**. Nesse intervalo era a malha CV que estava a segurar a corrente
sozinha.

---

# PARTE H — Os erros da v1

## H.1 O notch estava em paralelo, e tem de estar em série

A v1 escrevia:

```c
d_cv = integ_cv + notch_out;      /* ERRADO */
```

Mas o modelo em Python tem `L(s) = -KI/s · P(s) · N(s) · sensor(s) · e^{-sTd}` — **o notch está em
série com o integrador.**

`[F]` **Escrever em paralelo daria uma malha diferente daquela cujas margens foram calculadas.** As
margens de 67 a 87° do guia de controlo não se aplicariam.

Só apanhei isto porque fui verificar contra o modelo em vez de copiar o que tinha escrito de manhã.
**É o argumento a favor de derivar em vez de transcrever**, e custou zero porque foi apanhado antes
de haver código.

## H.2 O comportamento de arranque não estava previsto

`[F]` **Num arranque a frio, o `d_min` domina os primeiros ciclos todos.** Com o integrador a
arrancar em zero, o primeiro passo é da ordem de 1e-3, e o `V_bus/V_pv` está em 0.5. A malha CV só
ganha autoridade quando o integrador ultrapassar esse valor.

Isto apareceu ao escrever os testes: em quase todas as configurações o duty acabava colado ao limite
inferior, e o teste dizia "passou" sem estar a medir nada. Foi preciso passar a observar o
`integ_cv` em vez do duty.

`[F]` **E o HITL mediu quanto dura: 5052 tramas, ou meio segundo.** O comentário do `main.c` dizia
"centenas de ciclos". São milhares.

---

# PARTE I — O que o HITL encontrou

**Esta parte é nova na v4**, e é o resultado mais importante do dia 15 de agosto.

## I.1 Um estímulo, três defeitos

O caso (e) da matriz — arranque a frio a partir do circuito aberto — expôs **três defeitos que
nenhuma das 117 verificações de então via**. A razão é a mesma nos três: **são defeitos de
interação entre módulos**, e cada teste de módulo estava correto.

| # | Defeito | Onde | Porque escapou | Classe |
|---|---|---|---|---|
| 1 | Duty zero lido como low-side a conduzir | lançador e planta | o `test_protocol` não fecha a malha | interação |
| 2 | Semente do seguidor acima do `Voc` | `main.c` | o `test_mppt` inicializa o seguidor diretamente | interação |
| 3 | Inversão no empate a potência nula | `mppt.c` | não há empate exato nos testes sintéticos | interação |
| **4** | **`hal_fault_clear()` nunca chamada** | `main.c` e `supervisor.c` | **os testes passavam o `fault` como argumento** | **omissão** |

`[F]` **O quarto apareceu a 20 de agosto, ao ligar o comparador de hardware ao HITL, e é de outra
classe.** O `hal_fault_clear()` estava declarado no `hal.h`, implementado vazio e nunca chamado por
ninguém. Como a entrada de falha do HRTIM latcha, o `fault` continuava asserido depois do
arrefecimento independentemente de a condição ter passado, portanto **qualquer falha, mesmo
transitória, gastava o orçamento de tentativas inteiro e acabava latched**, e o `enter(s,
SUP_STOP)` era código inalcançável em hardware.

**A correção:** o supervisor ganhou `clear_request` e `cleared` no estado, pede a limpeza uma vez
por episódio, e só no tick seguinte julga se a condição persiste. O `main.c` chama o
`hal_fault_clear()` quando o pedido está posto.

`[I]` **Os três primeiros são de interação; este é de omissão**, e era estruturalmente invisível a
testes de módulo: um teste que fornece ele próprio o argumento `fault` nunca precisa de quem o
limpe. Só aparece quando a fonte do `fault` passa a ser um comparador que latcha — isto é, quando o
modelo representa o hardware em vez de o simplificar.

## I.2 O defeito que teria voado

`[F]` **O `main.c` fazia `mppt_init(&mppt, V_REF_MAX_V)`.**

`V_REF_MAX_V` são 62 V. O `Voc` vai de 52.2 V a 60 °C até 64.3 V a −20 °C. **A semente só era
atingível na ponta fria do envelope.**

**O que acontece quando a referência está acima do `Voc`.** A malha CV vê o `V_pv` abaixo da
referência e baixa o duty para o subir. O duty desce até bater no `d_min`. Aí `d·V_pv = V_bus` e a
corrente é exatamente zero — portanto a potência é zero, portanto o P&O não tem gradiente, portanto
não se move.

**Equilíbrio estável em potência zero, em qualquer dia acima de −20 °C.** Medido: um único valor de
duty em **29 001 tramas**, três segundos simulados, potência identicamente nula.

**O UAV teria descolado e não colhido nada.**

**A correção**, e repara que a intenção já estava no comentário do código:

```c
/* Start the tracker at open circuit and walk down */
mppt_init(&mppt, m.v_pv - MPPT_STEP_V);   /* o Voc MEDIDO, não uma constante */
```

Com o andar ainda aberto não flui corrente, portanto `m.v_pv` **é** o `Voc` verdadeiro daquele
instante, àquela temperatura e àquela irradiância. Um passo abaixo, para haver gradiente na primeira
comparação.

## I.3 O defeito sem sintoma determinista

`[F]` Depois de corrigir a semente, o bloqueio passou de permanente a durar 5131 tramas. **O que o
libertava era arredondamento.**

| Irradiância | Trama de libertação |
|---|---|
| 999 W/m² | 2727 |
| 1000 W/m² | 6054 |
| 1001 W/m² | 6054 |

**Uma variação de 0.1% muda o instante por um fator de 2.2, e duas irradiâncias diferentes libertam
na mesma trama ao dígito.** Isso não é física — física é monótona e contínua. É o momento em que a
diferença entre duas potências quase-nulas deixa de ser exatamente zero, decidido por bits de
arredondamento em vírgula flutuante.

**O tempo de arranque não era uma grandeza de projeto.** Na placa, com ruído de ADC em vez de
arredondamento determinístico, o empate quebrar-se-ia em sentidos aleatórios — e podia não quebrar.

**Depois da correção:** a corrente flui na trama **1665** a 999, 1000 e 1001 W/m², **a mesma ao
dígito**, e a eficiência de tracking assente é **99.99%**.

## I.4 O que isto diz sobre o método

`[I]` **Um estímulo, três defeitos.** Isso não é sorte — é a consequência de os testes de módulo e o
teste de sistema procurarem coisas diferentes.

Um teste de módulo pergunta *"esta função faz o que diz?"*. Todas faziam. O `mppt_step` invertia no
empate, como documentado; o `control_step` clampava no `d_min`, como documentado; o `hal_hitl.c`
reportava duty zero com o andar desligado, como documentado.

**O teste de sistema pergunta outra coisa: "o que é que estas peças fazem umas às outras?"** E a
resposta era: prendem-se mutuamente num equilíbrio que nenhuma delas prevê.

`[I]` **É a justificação metodológica do capítulo do HITL**, e passou de argumento a demonstração.

---

# PARTE J — O que falta, e por que ordem

## J.1 O HITL — feito, exceto um caso

| # | O quê | Estado |
|---|---|---|
| 1 | `hitl_plant.py` | ✔ **24 verificações** |
| 2 | `run_hitl.py` — lança o binário, troca tramas, regista | ✔ **15 ago** |
| 3 | Os estímulos da matriz | ✔ **sete medidos**; falta o (c) |
| 4 | **Modelar o trip por hardware** | **por fazer, e vale mais do que o (c)** |

`[I]` **Sobre o item 4.** A sobrecorrente não chega ao firmware por caminho nenhum em HITL: o
`hal_fault_active()` devolve sempre falso, e o supervisor não compara o `i_out` com o `I_TRIP_A`. O
comentário do `hal_hitl.c` que afirma o contrário está errado.

**Consequência: a política de faltas nunca corre ponta a ponta.** Só é exercitada pelos testes
unitários, que passam o `fault` como argumento — e foi exatamente aí que o `FAULT_COOLDOWN_S` esteve
errado por um fator de cinco.

## J.2 Depois, para a placa

| # | O quê | Precisa de | Estado |
|---|---|---|---|
| 4 | Relógio, GPIO, LEDs, UART | Nucleo | |
| 5 | **Orçamento da ISR com o DWT** | Nucleo | ✔ **feito, 15 ago** |
| 6 | HRTIM com duty fixo | Nucleo, AN4539 lido | |
| 7 | ADC síncrono com o HRTIM | Nucleo | |
| 8 | COMP + DAC + fault | Nucleo | |
| 9 | `hal_board.c` | tudo o acima | |

**Requisito para o passo 9, resolvido do lado do firmware a 20 de agosto.** O `main.c` chama agora
o `hal_fault_clear()` quando o supervisor põe `clear_request`. **O que falta é do lado da placa: a
implementação do `hal_board.c` tem de limpar mesmo a flag de falha do HRTIM.**

Se não limpar, o rearme não funciona na placa como funciona em HITL: a flag latcha, o `fault` fica
asserido depois do arrefecimento independentemente da condição, o orçamento de tentativas gasta-se
sempre, e **o conversor latcha à primeira falha, mesmo transitória**.

A semântica a implementar é **por nível, não por flanco**, tal como o periférico: limpar com a
condição ainda presente tem de voltar a latchar, e é essa a realidade que a política de retry
sobrevive em HITL.

---

# PARTE K — As constantes, com proveniência

| Constante | Valor | De onde vem | Estado |
|---|---|---|---|
| `F_SW_HZ` | 100 kHz | ripple do indutor e área do laço | `[F]` |
| `CONTROL_PERIOD_S` | 100 µs | `T_d` do modelo; as margens foram calculadas com ele | `[F]` |
| `MPPT_PERIOD_S` | 10 ms | bordo de nuvem a 5% por 10 ms | `[F]` |
| `KI_CV` | 6.54422 | `ω_c/\|P(0)\|` a 100 Hz no MPP | `[F]` |
| `KI_CC` | 9.66399 | `ω_c/\|∂i_L/∂d\|` a 500 Hz | `[F]` |
| `NOTCH_F0_HZ` | 1040 Hz | ressonância LC no MPP | `[F]` |
| `D_MAX` | 0.90 | **folga de duty a baixa tensão**, não o bootstrap | `[F]` |
| `D_MIN_MARGIN` | **0.0** | qualquer margem comanda corrente; ver D.6.1 | `[F]` |
| `AW_MARGIN` | 0.1 | insensível de 0.0 a 0.5; o teto é o ingrediente | `[F]` |
| `MPPT_STEP_V` | 0.25 V | 0.39% de `Voc` | `[F]` |
| `V_REF_MIN_V` | 30 V | só morde abaixo de 20 W/m², onde o array dá 3.6 W | `[F]` |
| `V_REF_MAX_V` | 62 V | **já não é a semente do seguidor**; ver I.2 | `[F]` |
| `I_LIMIT_A` | 14 A | especificação do conversor | `[F]` |
| `I_TRIP_A` | 22 A | acima do limite, abaixo da saturação do INA240 | `[F]` |
| `DEAD_TIME_S` | 100 ns | 3 a 4× o tempo de comutação estimado | `[I]` bancada |
| `V_PV_ABSENT_V` | 30 V | `Voc` só desce abaixo a 0.23 W/m² | `[F]` |
| `I_PV_ABSENT_A` | 0.1 A | margem única a 17 W/m²; protegido pela tensão | `[I]` média |
| `ABSENT_HOLD_S` | 5 s | 50 tiques do supervisor | `[F]` |
| `FAULT_COOLDOWN_S` | **0.5 s** | cinco tiques; a 100 ms era um só | `[F]` |
| `FAULT_MAX_RETRIES` | 5 | política; 2.5 s até latch | política |
| `T_DERATE_START/END_C` | 90 / 110 °C | indutor a 125 °C; política estável | `[F]` |
| `T_SENSOR_MIN/MAX_C` | −40 / 150 °C | banda de plausibilidade; ver F.6 | **`[F]` implementado** |
| **`ADC_VREF_V`** | **3.3 V** | **estava implícito nos fundos de escala e declarado em lado nenhum** | `[F]` |
| **`ADC_COUNTS`** | **4096** | **ADC de 12 bits do G474** | `[F]` |
| **`P_ZERO_W`** | **0.155 W** | **dois LSB de corrente à tensão do barramento; ver E.3.1** | `[F]` |

## K.1 As três constantes novas, e porque a proveniência importa

`[F]` **O `ADC_VREF_V` e o `ADC_COUNTS` já eram usados três vezes no `params.h` — em prosa.** Os
comentários diziam "full scale is 3.3 / 0.0476 = 69.3 V", "full scale 39.6 V", "full scale 13.2 A".
**Os 3.3 V estavam nos comentários e em nenhuma constante.**

É o mesmo defeito, visto do outro lado, que o `check_constants.py` tinha: um valor de que as
conclusões dependem, escrito onde nenhum código o pode ler.

O `P_ZERO_W` sai daí por aritmética: `2 × ADC_LSB_V × I_PV_SCALE × VBUS_V`. **Derivado, não
escolhido** — que é a disciplina que o `constants_check.md` estabelece.

## K.2 As que estavam erradas, e o que têm em comum

| Constante | Problema |
|---|---|
| `D_MIN_MARGIN` = 0.01 | comandava 20 a 28 A, e o arranque a frio falhava sempre |
| `FAULT_COOLDOWN_S` = 0.1 s | era **um único tique** do supervisor |
| `D_MAX` = 0.90 | valor certo, justificação errada |

**O que as duas primeiras têm em comum:** são grandezas cujo efeito **não é proporcional ao valor**.
A margem convertia-se em corrente por um fator de 2000; o cooldown convertia-se em tiques por um
fator de 10.

**A regra que daí sai: antes de aceitar uma constante, converte-a para a grandeza que ela realmente
controla.** Um ponto percentual de duty são vinte amperes. Cem milissegundos são um tique.

---

# PARTE L — O que ainda não está verificado

| # | Item | Confiança | Como fecha |
|---|---|---|---|
| 1 | `KI_CC` = 9.66399 | **`[F]`** | limiar reproduzido; teste (e) correu e não o contrariou |
| 2 | Resolução do HRTIM (~184 ps) | `[I]` média | RM0440 |
| 3 | **Orçamento da ISR** | **`[F]` medido** | **133 típico, 207 pior caso, 1.22%** |
| 4 | Margem do `d_min` | **fechado** | zero, verificado em toda a gama |
| 5 | Limiares térmicos 90/110 °C | **`[F]`** | indutor 125 °C, MOSFET 175 °C |
| 5b | Banda de plausibilidade do NTC | **`[F]` implementada** | ver F.6 |
| 5c | `I_PV_ABSENT` a 0.1 A | `[I]` média | margem única; protegido pela tensão |
| 6 | Dead-time de 100 ns | ponto de partida | bancada |
| 7 | Ruído analógico nas margens | por medir | só a placa responde |
| 8 | Consumo em STOP | `[I]` média | 23 Wh em 7 noites sem STOP, 0.4% da colheita |
| ~~9~~ | ~~Trip por hardware ponta a ponta~~ | **fechado 20 ago** | caso (i): 1 trama contra 972 |
| ~~10~~ | ~~Limpeza do fault do HRTIM~~ | **fechado 20 ago no firmware** | falta a implementação em `hal_board.c` |
| **11** | **NTC como proxy das junções** | **por medir** | o derate protege a placa com um sensor no indutor |

## L.1 O orçamento da ISR, medido

`[F]` **Nucleo-G474RE, revisão de silício `0x2003`, 170 MHz, modo boost, flash a 4 estados de
espera, prefetch e caches ligadas.**

| | típico | pior caso | % dos 17 000 ciclos |
|---|---|---|---|
| **hard float** | 133 | **207** | **1.22%** |
| soft float | 1578 | 1695 | 9.97% |

**Sobram 16 793 ciclos** para o ADC, a escrita no HRTIM e a entrada e saída da interrupção.

`[I]` **O resultado secundário vale por si.** O mecanismo realista de degradação é o ABI de vírgula
flutuante mal configurado — um literal sem sufixo `f` promove a expressão a `double` e passa a correr
em software. **Mesmo assim caberia**, com 10% do período. O rácio de 8.2× é a prova de que a FPU está
a ser usada.

**Compila-se com `-Wdouble-promotion` tratado como erro na mesma**, porque um resultado que cabe por
folga não é razão para deixar de o proteger.

---

## Se só memorizares seis coisas

1. **A HAL primeiro.** É o que torna o HITL possível, e o HITL é o único instrumento que mede o
   entregável central da coluna.
2. **O HITL corre em passo travado, não em tempo real.** A taxa da ligação não afeta os resultados.
   Em troca, não diz nada sobre timing, e segundos simulados custam milhares de tramas.
3. **A amostragem do ADC tem de vir do HRTIM.** Sem isso, ±9% de erro em toda a leitura de corrente,
   e nenhum número do relatório vale nada.
4. **O `d_min` é dinâmico, tem margem zero, e está a meio ponto percentual do funcionamento
   normal.** Qualquer margem positiva comanda corrente que o painel não entrega: um ponto percentual
   de duty são vinte amperes.
5. **Anti-windup é teto, não reconstrução.** O bumpless faz o arranque a frio estagnar.
6. **Um estímulo do HITL encontrou três defeitos, todos de interação.** Cada função fazia o que
   documentava; o que nenhuma previa era o que fariam umas às outras.
