# A placa PDU v1 — guia completo, do zero

**Versão:** 4, 15 de agosto de 2026. Substitui a v3.
**Estado do hardware:** encomendado à JLCPCB (W2026080405521308), em produção.

**Revisto a 7 de agosto.** As 29 contas do documento foram reverificadas e todas batem. Duas
correções: o requisito de firmware do duty mínimo passa a **margem zero** (F.3), e a justificação
do condensador de bootstrap estava errada — o valor continua certo, a razão é outra (E.3).

**Revisto a 15 de agosto, com quatro correções que o HITL e o `check_constants.py` forçaram.** A
justificação do `D_MAX` estava com a **causalidade invertida** (E.3): não é o bootstrap que fixa o
limite de duty, é o limite de duty que fixou o condensador. O arranque a frio deixou de ser
previsão e passou a medição (F.3). O rail do `VREF+` ganhou um dependente que não existia (F.4). E
a previsão do pico de corrente (I.1) **não coincide com o que foi medido** — a conclusão qualitativa
confirma-se, os números não, e isso fica declarado em vez de suavizado.

Este documento explica **o que é a placa, o que ela faz, como cada parte funciona, e porque é
que cada decisão foi tomada**. Não assume conhecimento de eletrónica de potência. No fim, deves
conseguir pegar em qualquer folha do esquemático e explicar cada componente.

---

## Índice

| Parte | Assunto |
|---|---|
| **A** | O problema que a placa resolve |
| **B** | O conversor buck, do zero |
| **C** | Porque síncrono, e o que isso custa |
| **D** | Folha 1: o andar de potência |
| **E** | Folha 2: o gate drive |
| **F** | Folha 3: o front-end analógico |
| **G** | Folha 4: a alimentação auxiliar |
| **H** | Folha 5: o micro-controlador |
| **I** | As proteções, e como se compõem |
| **J** | O layout, e porque é metade do projeto |
| **K** | As armadilhas que este projeto apanhou |
| **L** | Números de referência numa página |

---

# PARTE A — O problema que a placa resolve

## A.1 O sistema em que ela vive

```
   painel solar          PDU v1              bateria           avião
   84 células      ┌──────────────┐        6S12P Li-ion      motor +
   em série   ───► │  conversor   │ ───►   ~829 Wh      ───► aviónica
   48 V, 6 A       │  48 V → 24 V │        24 V nominal      45 W
                   └──────────────┘
```

O painel produz a **48 V**, a bateria quer **24 V**, e as duas coisas não se ligam diretamente.
Alguém tem de converter, e tem de o fazer sem desperdiçar energia, porque cada watt perdido é
energia que o avião não tem à noite.

## A.2 Porque não se liga o painel direto à bateria

Três razões, e a terceira é a que dá nome ao projeto.

**Tensão errada.** 48 V ligados a uma bateria de 24 V destruiriam a bateria.

**Nada limitaria a corrente.** O painel entregaria o que conseguisse e a bateria aceitaria até
se danificar.

**E, sobretudo, o painel só dá o máximo num ponto específico.** Um painel solar não é uma fonte
de tensão nem de corrente. Tem uma curva:

```
 I │
   │──────────╮                     A potência é I × V, ou seja a área
   │ Isc      │╲                    do retângulo. É máxima num ponto
   │           ╲  ← MPP             concreto da curva, o MPP.
   │            ╲
   │             ╲
   └──────────────┴──── V
                  Voc
```

Se ligares o painel a uma carga qualquer, ele fica onde a carga o puser, e isso quase nunca é o
MPP. **A função central da placa é forçar o painel a operar no MPP em permanência**, à medida
que o sol muda. Isso chama-se MPPT, Maximum Power Point Tracking.

## A.3 O que a placa faz, então

1. Converte 48 V em 24 V com o mínimo de perdas
2. Ajusta continuamente o ponto de operação para maximizar a potência colhida
3. Limita a corrente para não danificar nada
4. Mede-se a si própria, para o firmware saber o que se passa
5. Protege-se de sobrecorrente e sobreaquecimento
6. Alimenta-se a si própria a partir dos 48 V do painel

---

# PARTE B — O conversor buck, do zero

## B.1 A ideia errada primeiro

Como baixar 48 V para 24 V? A forma óbvia é um divisor resistivo, ou um regulador linear. Ambos
funcionam e ambos são inúteis aqui.

Um regulador linear com 14 A a passar e 24 V de queda dissipa `24 × 14 = 336 W` em calor.
**Mais potência do que o painel inteiro produz.** A eficiência seria 50% no melhor caso.

## B.2 A ideia certa: comutar em vez de resistir

O truque é não desperdiçar energia, é **entregá-la aos bocados**.

Imagina um interruptor entre o painel e a carga. Se o fechares metade do tempo e o abrires a
outra metade, a tensão média à saída é metade da entrada. E um interruptor ideal não dissipa
nada: fechado tem tensão zero aos terminais, aberto tem corrente zero. **Potência é tensão vezes
corrente, portanto nos dois estados é zero.**

O problema é que a saída fica aos pulsos, e a bateria quer contínuo. Resolve-se com um filtro.

## B.3 O papel do indutor

Um indutor opõe-se a mudanças de corrente. A relação é:

```
V_L = L · di/dt
```

Ou seja, para mudar a corrente depressa precisas de muita tensão. Com um indutor grande, a
corrente quase não muda dentro de um ciclo de comutação, e o que sai é praticamente contínuo.

O ciclo:

```
Q1 fechado (tempo D·T):        Q1 aberto (tempo (1−D)·T):
                                
 48V ──[Q1]──╥──[L]──► 24V      48V ──[  ]──╥──[L]──► 24V
             ║                              ║
            GND                     GND ───[Q2]
             
 corrente sobe: V_L = 48−24     corrente desce: V_L = 0−24
                = +24 V                        = −24 V
```

Em regime permanente a corrente tem de voltar ao mesmo valor ao fim de um ciclo, ou seja a
subida iguala a descida:

```
(Vin − Vout) · D · T = Vout · (1 − D) · T
```

Simplificando, chega-se à relação fundamental do buck:

```
Vout = D · Vin
```

**O duty cycle D controla a tensão de saída.** Com `Vin = 48` e `Vout = 24`, tens `D = 0.5`.

## B.4 O ripple de corrente

A corrente não é perfeitamente constante, oscila em torno da média. Essa oscilação chama-se
ripple, e calcula-se assim:

```
ΔI_L = Vout · (1 − D) / (L · f_sw)
```

Com os teus números:

```
ΔI_L = 24 × 0.5 / (47 µH × 100 kHz) = 2.55 A pico a pico
```

Sobre uma média de 14 A, são 18%. É um valor saudável: mais ripple exigiria condensadores
maiores, menos ripple exigiria um indutor maior e mais pesado.

**Este número vai aparecer outra vez**, quando falarmos de amostragem do ADC na Parte F.

---

# PARTE C — Porque síncrono, e o que isso custa

## C.1 O díodo que se substitui

Na versão simples do buck, o Q2 é um díodo. Quando o Q1 abre, o indutor puxa corrente e o díodo
conduz para fechar o caminho.

Um díodo tem queda de ~0.5 V quando conduz. Com 14 A e a conduzir metade do tempo:

```
P = 0.5 V × 14 A × 0.5 = 3.5 W
```

Contra uma colheita total de ~275 W de pico, são 1.3% perdidos só ali.

## C.2 O MOSFET no lugar do díodo

Um MOSFET ligado comporta-se como uma resistência muito pequena. O teu ISC027N10NM6 tem
**2.7 mΩ no máximo** a 25 °C. A mesma corrente:

```
P = 14² × 2.7 mΩ × 0.5 = 0.26 W
```

**Treze vezes menos.** É isso que significa "síncrono": o díodo é substituído por um interruptor
ativo, comandado em sincronia com o primeiro.

## C.3 O preço: o dead-time

Se os dois MOSFETs estiverem ligados ao mesmo tempo, mesmo por nanossegundos, ligas os 48 V
diretamente à massa através deles. Chama-se shoot-through e destrói os dois.

A defesa é o **dead-time**: uma pausa curta entre desligar um e ligar o outro. No teu projeto é
gerado pelo periférico HRTIM do STM32, que tem resolução de picossegundos precisamente para isto.

## C.4 O segundo preço: o Miller turn-on

Este é mais subtil e é a razão de várias decisões de layout.

Quando o Q1 liga, o nó entre os dois MOSFETs (o **nó SW**) sobe de 0 para 48 V em ~20 ns:

```
dV/dt = 48 V / 20 ns = 2.4 × 10⁹ V/s
```

O Q2, que está desligado, tem uma capacidade parasita entre o dreno (que está no SW, a subir) e
a porta. Chama-se capacidade de Miller, `Cgd`. Essa transição injeta corrente na porta do Q2:

```
i = Cgd · dV/dt
```

Se essa corrente encontrar impedância suficiente no caminho de volta ao source, a tensão na porta
sobe. **Se ultrapassar o limiar, o Q2 liga durante a transição em que o Q1 também está ligado**,
e tens shoot-through apesar do dead-time.

A defesa é impedância baixa entre porta e source durante a transição, o que significa **laço de
gate curto**. Voltamos a isto na Parte J.

---

# PARTE D — Folha 1: o andar de potência

## D.1 O que lá está

```
J4 (PV+) → R29 (shunt 5mΩ) → [Cin] → Q1 → SW → L2 → R30 (shunt 2mΩ) → [Cout] → J5 (VBUS+)
                                       │
                                      Q2
                                       │
                                      GND
```

## D.2 Os MOSFETs Q1 e Q2

**Infineon ISC027N10NM6**, encapsulamento TDSON-8.

| Parâmetro | Valor | Porque importa |
|---|---|---|
| Tensão | **100 V** | o painel dá 64.3 V de Voc a −20 °C; sobram 36 V de margem para overshoot |
| Rds_on | **2.7 mΩ máx** a 25 °C | dissipação de condução; sobe ~1.5× a 100 °C |
| Qg | **58 nC típ** | determina o condensador de bootstrap e a corrente do driver |
| RthJC | 0.34 °C/W | foi o critério de seleção contra o Vishay SiJ470DP (1.8 °C/W) |

Dissipação estimada: **Q1 ~0.8 W** (condução mais comutação), **Q2 ~0.4 W** (só condução, porque
comuta com tensão quase nula graças ao dead-time).

## D.3 O indutor L2

**Würth 7443783533470**, série WE-HCFT.

| Parâmetro | Valor |
|---|---|
| Indutância | 47 µH ±20% |
| DCR | **11.8 mΩ típ**, 12.98 máx a 20 °C |
| Corrente nominal I_R | 19.3 A (ΔT = 50 K) |
| Saturação I_SAT30% | 32.3 A |
| Corpo | 34.5 × 36.0 × **35.0 mm** |
| Montagem | **THT, 4 pinos** (2 e 3 só mecânicos) |

**Duas margens a verificar sempre num indutor:**

*Térmica*: 19.3 A contra os teus 14 A. Pela lei do quadrado, a subida a 14 A ronda os 26 K.

*Saturação*: 32.3 A contra o teu trip de 22 A. Se um indutor satura, a indutância colapsa, a
corrente dispara e destrói os MOSFETs. É a falha mais violenta possível num buck.

**É o componente mais alto da placa, com 35 mm**, e a maior fonte de calor com ~2.3 W.

## D.4 Os condensadores de entrada

Há dois tipos e servem coisas diferentes.

**Bulk: 3 × 39 µF polímero** (Panasonic 100SXV39M, série OS-CON). Fornecem a energia média e
absorvem o grosso do ripple de baixa frequência.

**Alta frequência: 8 × 2.2 µF cerâmicos 1210** (TDK, 100 V). Fornecem os picos rápidos da
comutação. São estes que fecham o laço de comutação, e por isso têm de estar fisicamente colados
aos MOSFETs.

**A conta do ripple**, e é a que dimensiona o banco:

```
Irms(Cin) = Iout · √(D · (1−D)) = 14 × √(0.5 × 0.5) = 7.0 A RMS
```

O pior caso é `D = 0.5`, que é **exatamente o teu ponto de operação nominal**. Azar.

A repartição entre os dois tipos não é intuitiva. A 100 kHz:

```
8 cerâmicos, com derating de tensão a 48 V ≈ 12 µF  →  |Z| ≈ 133 mΩ
3 polímeros, ESR de 30 mΩ em paralelo               →  |Z| ≈  17 mΩ
```

**Os polímeros têm impedância oito vezes menor e levam ~90% do ripple**, ou seja ~2.1 A cada,
contra 3.0 A de especificação. Passa com 30% de margem, e só porque a especificação de 3 A vale
para temperatura de caixa abaixo de 105 °C. Acima disso cai para 940 mA.

## D.5 Os shunts

Um shunt é uma resistência muito pequena e muito precisa, posta no caminho da corrente para a
medir pela lei de Ohm.

| Shunt | Valor | Onde | Sinal a corrente nominal |
|---|---|---|---|
| **R29** | 5 mΩ | entrada, corrente do painel | 6.5 A × 5 mΩ = **32 mV** |
| **R30** | 2 mΩ | saída, corrente para a bateria | 14 A × 2 mΩ = **28 mV** |

Os valores são diferentes porque as correntes são diferentes: o painel dá no máximo ~6.5 A, a
saída leva 14 A. Escolhem-se para o sinal ficar na gama certa sem dissipar demais.

`R29` dissipa 0.21 W, `R30` dissipa 0.39 W. Ambos em 2512, que aguenta 3 W.

## D.6 A medição Kelvin, e porque existem os net ties

**Este é um dos conceitos mais importantes da placa.**

O shunt R30 tem 2 mΩ. Mas o cobre da pista que lhe leva os 14 A também tem resistência: uns 5 mm
de vazamento com 4 mm de largura em cobre de 1 oz têm ~0.6 mΩ.

Se ligares o fio de medição **à pista** em vez de **ao terminal do elemento resistivo**, medes:

```
14 A × (2 + 0.6) mΩ = 36 mV     em vez de     14 A × 2 mΩ = 28 mV
```

**Um erro de 30% na medição que é o entregável central da tua bancada.**

A solução Kelvin é ligar quatro fios em vez de dois: dois para levar a corrente, dois para medir
a tensão, ligados exatamente onde o elemento resistivo começa e acaba.

Num esquemático, os dois fios seriam a mesma net e o software ligá-los-ia onde lhe desse jeito.
**Os net ties RJ1 a RJ4 existem para forçar o ponto de derivação** sobre o pad do shunt. São
componentes fictícios que dizem ao Altium "aqui a ligação faz-se neste ponto exato".

---

# PARTE E — Folha 2: o gate drive

## E.1 O problema

Um MOSFET liga-se aplicando tensão à porta. Mas há duas dificuldades.

**A porta é um condensador.** Para ligar em nanossegundos tens de a carregar com amperes durante
esse tempo. Um pino de GPIO do micro dá miliamperes.

**O MOSFET de cima tem referência flutuante.** O source do Q1 está no nó SW, que salta entre 0 e
48 V. Para o ligar, precisas de uma tensão **acima dos 48 V**.

## E.2 A solução: o driver e o bootstrap

**U1 = TI UCC27211**, SOIC-8. Recebe os sinais lógicos do micro e produz pulsos de corrente forte.

O truque para a tensão flutuante chama-se **bootstrap**:

```
Quando o SW está em baixo (0 V):        Quando o SW sobe para 48 V:
                                        
  12V ──[díodo]──┬── HB                   HB = 48 + 12 = 60 V
                 │                                  ↑
                C6 (100 nF)                       C6 "boia" a carga
                 │                                  para cima
  SW = 0 V ──────┴── HS                   HS = 48 V
```

O condensador C6 carrega-se a 12 V quando o nó está em baixo, e quando o nó sobe leva a carga
consigo. A diferença entre HB e HS mantém-se em 12 V, que é o que o Q1 precisa na porta.

## E.3 O dimensionamento do C6

Cada vez que o Q1 liga, o C6 fornece a carga da porta e a sua tensão desce:

```
ΔV_HB = Qg / C6 = 58 nC / 100 nF = 0.58 V
```

A 12 V de rail, uma queda de 0.58 V é irrelevante, e o Rds_on é plano acima de 8 V de Vgs.

A TI especifica **0.022 a 0.1 µF** para este condensador. Uma versão anterior do projeto tinha
1 µF, dez vezes acima, e foi corrigido para 100 nF. **A correção está certa; a justificação que a
v2 deste guia dava não estava.**

A v2 dizia que o problema era a corrente de inrush, com um pico de ~18 A ao carregar 1 µF. Mas
numa carga RC, `i(t) = (V/R)·e^(−t/RC)`, e **o pico em `t = 0` é `V/R`, independente de `C`**. Com
os 0.55 Ω do díodo interno, são 21.8 A tanto para 1 µF como para 100 nF. Só a **duração** muda.

**A razão verdadeira é a janela de recarga a duty alto.** O bootstrap só recarrega enquanto o
low-side conduz, e esse tempo encolhe à medida que o duty sobe. No `D_MAX` de 0.90 a 100 kHz, são
1 µs:

| `C6` | `τ = R·C` | Carga a `D` = 0.5 (5 µs) | Carga a `D` = 0.90 (1 µs) |
|---|---|---|---|
| 1 µF | 550 ns | 100% | **83.8%** |
| 220 nF | 121 ns | 100% | 100% |
| **100 nF** | **55 ns** | **100%** | **100%** |
| 22 nF | 12 ns | 100% | 100% |

`[F]` **Com 1 µF o condensador não recarrega por completo no duty máximo**, e a queda de `Qg/C6`
acumula ciclo a ciclo até o Q1 deixar de ligar bem. Com 100 nF recarrega a 100% em todo o
envelope.

Repara que isto liga ao `D_MAX = 0.90` do firmware, mas **no sentido contrário ao que parece**.

`[F]` **Não é o bootstrap que fixa o `D_MAX`.** A tabela acima mostra que o `C6` de 100 nF recarrega
a 100% em todo o envelope, e o `check_constants.py` confirma que continua a recarregar a 100% **até
`D` = 0.98**. Só a 0.98 é que a janela de 200 ns menos o dead-time chega a zero.

**O que fixa o `D_MAX` é a folga de duty a baixa tensão de painel.** Com a bateria cheia a 25.2 V e
o painel a 30 V, o duty necessário para os 14 A é **0.8508** — o pior caso do envelope, com 0.0492
de folga até 0.90.

Portanto a leitura correta é: **o `D_MAX` foi escolhido pela missão, e o `C6` foi depois
dimensionado para recarregar dentro da janela que esse `D_MAX` deixa.** A análise desta secção é o
segundo passo, não o primeiro.

`[I]` **Consequência prática, e é por isso que a distinção importa.** Se alguma vez for preciso subir
o `D_MAX`, este guia na versão anterior sugeria que o bootstrap o impedia. Não impede — há espaço
até 0.98. O obstáculo verdadeiro é a restrição C: abaixo de ~28 V de painel o clamp inferior começa a
bater no limite superior, e o `V_REF_MIN` de 30 V é o que mantém a malha fora dessa zona.

## E.4 As resistências de gate

**R10 e R12, 4.7 Ω.** Limitam a velocidade de comutação.

Há um compromisso real aqui. Comutar depressa reduz as perdas de comutação (menos tempo com
tensão e corrente simultâneas), mas gera mais ruído e mais overshoot. Comutar devagar é o
contrário. 4.7 Ω é um valor de partida; ajusta-se na bancada se for preciso.

## E.5 Os pull-downs

**R11 e R13** nos pinos de entrada do driver, **R31 e R32** nas portas dos MOSFETs. Todos 10k.

Existem para garantir que os MOSFETs ficam desligados **enquanto o micro não está a comandar**:
durante o power-up, durante um reset, ou se um pino ficar em alta impedância. Sem eles, um
MOSFET podia ligar por acaso.

---

# PARTE F — Folha 3: o front-end analógico

## F.1 O que o micro precisa de saber

Cinco grandezas:

| Sinal | Para quê | Pino |
|---|---|---|
| Tensão do painel | MPPT (é a variável que o controlo regula) | PA3 |
| Corrente do painel | MPPT (P = V × I) | PA2 |
| Tensão da bateria | supervisão e limite de duty | PB0 |
| Corrente de saída | limite de corrente e trip | PA1 |
| Temperatura do indutor | envelope térmico e derating | PB12 |

## F.2 Medir corrente: os INA240

Os 28 mV do shunt são pequenos demais para o ADC ler bem. O **INA240A2** amplifica por 50:

```
14 A × 2 mΩ × 50 = 1.40 V
22 A (trip) × 2 mΩ × 50 = 2.20 V
saturação a ~31 A
```

O trip cabe dentro da gama com folga, e a saturação está **acima** do trip, o que importa: se
saturasse antes, o comparador nunca veria o limiar.

**Detalhe que quase matou a placa:** o INA240 existe em várias versões de ganho. A A3 tem ganho
100, o que saturaria a 16.5 A, **abaixo do trip de 22 A**. Foi apanhado a meio do projeto e
corrigido para a A2.

Segundo detalhe: o INA240 vem em TSSOP e em SOIC, e **os pinos estão em ordem diferente**. Usar
o símbolo errado com o footprint certo faz a placa nascer morta. Verificado pino a pino.

## F.3 Medição unidirecional, e o que isso implica

Os pinos REF1 e REF2 dos dois INA240 estão ligados à massa. Isso põe a saída referenciada a 0 V,
ou seja **só mede corrente positiva**.

Um buck síncrono é bidirecional: se o duty cair abaixo de `Vbus/Vin`, a corrente do indutor
inverte e a bateria começa a injetar no painel. **O sensor satura em zero e não vê nada.**

Porque não se corrigiu: o offset padrão (REF1 a VS, REF2 a GND) põe a saída a meio, dando ±16.5 A
úteis, **abaixo do trip de 22 A**. Perderias a capacidade de medir o próprio limiar de proteção.

A decisão foi manter unidirecional e **resolver por firmware**: travar o duty mínimo em
`d ≥ Vbus/Vin_medido`, **sem margem nenhuma**. É uma limitação assumida e declarada.

**A margem tem de ser exatamente zero, e isso não é detalhe.** A v2 deste documento dizia "com
margem", e o firmware chegou a levar 0.01.

Em regime, `i_L = (d·V_pv − V_bus)/R_L`, portanto **um limite em `V_bus/V_pv + margem` comanda uma
corrente de `margem·V_pv/R_L`**. Com 0.01 isso são 20.8 A no ponto nominal e 27.7 A perto de
circuito aberto — acima do limite de 14 A e acima do trip de 22 A.

E o limite realimenta-se: depende do `V_pv`, e subir o duty faz descer o `V_pv`. Simulado, o
arranque a frio colapsa de 57 para 27 V em 10 ms e fica preso no duty máximo, com 58.7% de captura.
Numa queda brusca de irradiância chega a produzir −4.7 A, que é **exatamente a corrente inversa
que o limite existe para impedir**.

`[F]` **A margem admissível a 100 W/m² é uma vez e meia o passo de quantização do ADC.** Não há
valor fixo que sirva. Ver `cold_start_analysis.md`.

`[F]` **Corrigido a 7 de agosto para margem zero, e confirmado em HITL a 15.** Com firmware real
contra a planta não-linear, o arranque a frio assenta a 48.46 V contra um pico de 48.42 V, captura
283.9 de 283.9 W disponíveis, e a eficiência de tracking em regime assente é **99.99%**.

**E o limite continua necessário.** Sem ele por completo, o pico de corrente no arranque é de
**59.2 A** contra 12.5 A com ele. Não era o limite que estava errado, era a margem.

## F.4 Medir tensão: os divisores

Para medir 48 V com um ADC que só aguenta 3.3 V, usa-se um divisor.

**Divisor do painel:** duas de 100k em série em cima, 10k em baixo.

```
fator = 10k / (100k + 100k + 10k) = 0.0476
64 V × 0.0476 = 3.05 V     ← cabe nos 3.3 V com margem
```

As duas de 100k em série em vez de uma de 200k existem porque um resistor 0603 tem tensão máxima
por componente, e 64 V num só seria demais. Dividindo em dois, cada um vê 32 V.

**Divisor do bus:** 110k em cima, 10k em baixo, fator 0.0833.

## F.5 O polo do sensor, e porque importa ao controlo

Cada divisor tem um condensador de filtro (C26, C27, de 10 nF). Com a resistência de Thévenin do
divisor do painel:

```
R_th = (200k ∥ 10k) = 9.52 kΩ
f_polo = 1 / (2π × 9520 × 10 nF) = 1672 Hz
```

**Este polo faz parte da malha de controlo** e esteve ausente do modelo durante meses. Custa 1 a
4 graus de margem de fase no crossover, ou seja é inofensivo, mas tinha de estar lá. Falamos
disto no guia de controlo.

## F.6 O NTC

Um NTC é uma resistência que desce com a temperatura, colada ao indutor. Com R17 de 10k a puxar
para os 3V3_A:

```
25 °C   →  1.65 V
100 °C  →  0.22 V
```

Com o C23 de 100 nF, o polo fica em ~318 Hz. Temperatura é um sinal lento, portanto filtragem
pesada é desejável.

## F.7 A separação analógica

Os 3.3 V do micro e os 3.3 V da parte analógica estão separados por um **ferrite FB1**. A ideia é
o ruído digital não sujar as medições.

**Mas há uma armadilha:** um ferrite é uma indutância (uns 1 µH na banda de centenas de kHz). Com
o condensador do lado analógico, forma um circuito ressonante:

```
só com C8 (1 µF) e C9 (100 nF):
f_res = 1 / (2π √(1 µH × 1.1 µF)) ≈ 152 kHz,  Q ≈ 8
```

Ou seja, **um pico de ~18 dB no rail que alimenta o VREF+ do ADC**, e o teu conversor comuta a
100 kHz. O filtro que devia limpar estaria a amplificar exatamente a banda errada.

Corrigiu-se acrescentando o C48 (10 µF) do lado analógico: a ressonância desce para ~46 kHz e os
100 kHz passam a ser atenuados.

`[F]` **E este rail ganhou um dependente a 15 de agosto que não existia quando isto foi escrito.** O
`params.h` passou a declarar `ADC_VREF_V = 3.3f` explicitamente — estava implícito nos fundos de
escala citados em comentários e em constante nenhuma — e daí deriva o `P_ZERO_W`, o limiar de
potência nula do seguidor de máxima potência.

O `P_ZERO_W` são **dois LSB de corrente à tensão do barramento, 0.155 W**, e existe para corrigir um
defeito de firmware que o HITL encontrou: no circuito aberto o seguidor via potência exatamente nula
dos dois lados de cada perturbação e ficava preso a oscilar entre dois pontos, com o instante de
libertação decidido por arredondamento.

`[I]` **Ou seja, a correção desse defeito depende da exatidão do `VREF+`.** Com margem de sobra —
dois LSB contra um pico de ressonância que o C48 já baixou para 46 kHz — mas a dependência é real. Se
alguma vez o C48 for retirado por razões de espaço, este é um dos sítios a reavaliar.

---

# PARTE G — Folha 4: a alimentação auxiliar

## G.1 O problema do ovo e da galinha

O micro precisa de 3.3 V. O gate drive precisa de 12 V. A placa só tem os 48 V do painel.
**Tem de gerar as suas próprias tensões de comando.**

## G.2 A cadeia

```
PV+ (48V) → U4 LM5164 → 12 V → U5 MagI3C → 3.3 V → FB1 → 3.3 V analógico
```

**U4 = TI LM5164**, um buck em miniatura de 100 V de entrada e 1 A.

| Componente | Valor | Função |
|---|---|---|
| R5 = 100k | RON | define a frequência: `R = Vout × 2500 / fsw` → **300 kHz** |
| L1 = 68 µH | | ripple de 447 mA, pico 0.72 A contra 1.5 A de limite |
| R4/R6 = 90.9k/10k | FB | `Vout = 1.2 × (1 + 90.9/10) = 12.11 V` |
| R2/R3 = 1M/90.9k | UVLO | liga a **18.0 V**, desliga a 16.8 V |
| C4 = 2.2 nF | BST | **exigido pelo datasheet; um valor maior danifica o regulador** |
| C10 = 1 nF | CFF | injeção de ripple, obrigatória num controlador COT |

**U5 = Würth MagI3C 173010335**, módulo de 12 → 3.3 V. Um módulo já traz o indutor lá dentro,
portanto é praticamente ligar e usar. Pede 10 µF na entrada (C49) e 22 µF na saída (C17).

## G.3 O UVLO e porque está em 18 V

Ao amanhecer, o painel começa a produzir uns volts. Se a placa tentasse arrancar aí, arrancava e
morria em ciclo. O UVLO impede o LM5164 de ligar abaixo de 18 V.

E há uma restrição do outro lado: a baixa irradiância o MPP do painel desce até 35 a 38 V. O UVLO
tem de ficar bem abaixo disso, senão terias brown-out em pleno funcionamento. **18 V dá 17 V de
margem.**

## G.4 O pad térmico

O LM5164 tem um pad térmico exposto por baixo. Se não for ligado a cobre com vias, o chip entra
em thermal shutdown. Tem 6 vias no layout.

## G.5 Um efeito colateral a conhecer

O auxiliar liga-se a **PV+, a montante do shunt R29**. Isso é deliberado: define bem a fronteira
de medição de eficiência do conversor, e não desloca o MPP porque subtrai uma potência
aproximadamente constante.

Mas significa que **o consumo próprio da placa não é medido por sensor nenhum**.

E há um segundo efeito: com os dois MOSFETs desligados, existe caminho da bateria para o VIN
através do díodo de corpo do Q1. **De noite o VIN fica a ~23 V, acima do UVLO, e a placa fica
acordada.** Resolve-se por firmware, detetando ausência de painel e indo para STOP.

---

# PARTE H — Folha 5: o micro-controlador

## H.1 A escolha

**STM32G474CBT6**, LQFP48. Não é um micro genérico, é da família com periféricos desenhados para
controlo de potência digital.

## H.2 Os periféricos que decidem o projeto

**HRTIM (High-Resolution Timer).** Gera o PWM que comanda os MOSFETs, com resolução de
picossegundos e dead-time preciso. É o periférico-estrela e a razão da escolha da família. Os
canais usados são `HRTIM1_CHA1` e `CHA2`, nos pinos PA8 e PA9.

**ADC.** Converte os cinco sinais analógicos. O disparo vem do HRTIM, o que é obrigatório e não
opcional, ver H.4.

**COMP + DAC.** Aqui está a peça mais elegante do projeto. Um comparador interno compara a
corrente de saída com um limiar posto por um DAC interno. Se exceder 22 A, dispara diretamente a
entrada de falha do HRTIM, **que desliga o PWM em menos de um microssegundo sem passar pelo
software.**

O `I_OUT_SNS` está no **PA1, que é o COMP1_INP**. Não é coincidência, foi escolhido para isso.

### H.2.1 As camadas de proteção passaram a ter número, a 20 de agosto

`[F]` **No caso (i) do HITL, com duas células em curto num pack 6S, o comparador abriu o andar uma
trama depois do curto e o supervisor só teve conhecimento dele 972 tramas depois — 97 ms.**

| Camada | Quando atuou |
|---|---|
| COMP1 no HRTIM | **1 trama**, e na placa em menos de 1 µs |
| Malha de corrente | 10 kHz, ou seja não podia responder a tempo |
| Supervisor | **972 tramas**, porque corre a 10 Hz |

Três ordens de grandeza entre a camada de hardware e a de software, e a razão é estrutural: o
supervisor corre a 10 Hz contra um período de controlo de 100 µs. **Nenhuma malha de software podia
ter respondido**, e é isso que justifica o COMP1 no PA1 em vez de uma verificação em firmware.

**E a entrada de falha do HRTIM latcha**, o que tem consequência de firmware e não de placa: o
`hal_fault_clear()` do `hal_board.c` **tem de limpar mesmo a flag**. Se não limpar, o `fault`
continua asserido depois do arrefecimento independentemente de a condição ter passado, o orçamento
de tentativas gasta-se sempre, e o conversor latcha à primeira falha, mesmo transitória. Foi
exatamente esse o quarto defeito encontrado ao ligar o caso (i).

`[I]` **Ressalva de modelo:** o comparador é avaliado por subpasso de 10 µs no HITL, onde a placa
responde em menos de 1 µs. A 1.8×10⁵ A/s isso deixa o pico modelado chegar a 23.29 A contra os
~22.2 A que a placa veria. O erro é conservador, mas é discretização e não física.

**UART** para o HITL e registo de dados, **SWD** para programação.

## H.3 O mapa de pinos

| Pino | Função |
|---|---|
| PA1 | I_OUT_SNS (COMP1_INP, trip) |
| PA2 | I_PV_SNS |
| PA3 | V_PV_SNS |
| PB0 | V_BUS_SNS |
| PB12 | NTC_SNS |
| PA8 / PA9 | PWM_H / PWM_L (HRTIM CHA1/CHA2) |
| PB2 | PGOOD (leitura do estado do auxiliar) |
| PA11 / PA12 | LED heartbeat / LED fault |
| PA13 / PA14 | SWDIO / SWCLK |
| PA15 / PB3 | UART RX / TX |
| PB8 | BOOT0 |

## H.4 A amostragem síncrona, e porque é obrigatória

Recorda o ripple do indutor: **2.55 A pico a pico**. O shunt de saída está depois do indutor,
portanto vê esse ripple completo. Com ganho 50 e 2 mΩ, são ±128 mV a chegar ao ADC.

O filtro RC do canal de corrente é 100 Ω com 1 nF, ou seja polo a **1.59 MHz**. Não filtra nada.

E não pode filtrar: **o mesmo nó alimenta o comparador do trip**, e filtrar atrasaria a proteção.

A solução é amostrar sempre no mesmo ponto do ciclo, a meio do tempo ON, onde a corrente
instantânea iguala a média. **O disparo do ADC tem de vir do HRTIM.** É requisito de firmware, e
sem ele todas as leituras de corrente têm ±9% de erro aleatório.

## H.5 A rede de segurança

**BOOT0 (PB8)** com jumper J2: força o micro a entrar no bootloader se o firmware ficar
inutilizável. É o seguro contra tijolar a placa.

**LEDs** de heartbeat e fault, para diagnóstico visual imediato no bring-up.

**O micro corre em HSI**, o oscilador interno, porque o cristal externo ficou DNP. ±1% chega
para o HRTIM a 100 kHz, para a UART e para o período do P&O.

---

# PARTE I — As proteções, e como se compõem

As proteções formam camadas com tempos de resposta muito diferentes.

| Camada | Limiar | Tempo | Mecanismo |
|---|---|---|---|
| Limite de corrente (CC) | 14 A | ~ms | malha de controlo em software |
| **Trip por hardware** | **22 A** | **< 1 µs** | COMP + DAC → fault do HRTIM |
| Saturação do indutor | 32.3 A | — | limite físico, nunca deve ser atingido |
| Derating térmico | NTC | ~s | firmware reduz o limite de corrente |
| UVLO do auxiliar | 18 V | — | não arranca com painel fraco |

## I.1 Porque 22 A e não 16 A

Há uma conta que justifica a margem. Num degrau instantâneo de +50% de irradiância, a corrente
pica a **21 A cerca de 0.5 ms depois do degrau, antes de a malha de CC engatar a 1.4 ms**.

O pico é dominado pela física do LC, não pela malha, portanto nenhum controlo o evitaria. O trip
por hardware é o backstop para transitórios mais rápidos que o controlo. Com uma rampa realista
de 20 ms, o pico fica em 16 A.

**A margem 14 → 22 A é quase toda consumida no caso patológico.** É por isso que existe.

`[F]` **Medido em HITL a 15 de agosto, e a conclusão qualitativa confirma-se.** Com um degrau de 400
para 1000 W/m² — ou seja +150%, três vezes o degrau desta análise — o pico é de **19.763 A na trama
+6, isto é 0.60 ms depois do degrau**, e ocorre **antes** de qualquer malha poder reagir. Seis
períodos de controlo não chegam.

**A atribuição à física do LC confirma-se por aritmética independente:** para subir 14.1 A em 600 µs
são precisos 23 500 A/s, o que exige o `V_pv` cerca de 2.65 V acima do equilíbrio — compatível com o
`C_in` de 128 µF a receber o excesso de fotocorrente e o indutor a ultrapassar depois.

`[I]` **Mas os números não coincidem com esta previsão, e vale dizê-lo em vez de suavizar.** Um degrau
três vezes maior deu um pico **menor** — 19.763 contra 21 A — e a corrente ficou regulada dentro de
2% do limite aos **7.8 ms**, não aos 1.4 ms previstos. As premissas desta secção quanto a tensão de
barramento e ponto de partida não estão declaradas; a medição foi feita ao piso da bateria, 20 V,
com o painel a 0 °C. **Enquanto as premissas não forem reconciliadas, não se deve citar
concordância.**

`[F]` **E há um número novo que é o que vale citar.** O pico de 19.763 A é sobretudo consequência de
o degrau ser instantâneo, o que não acontece na atmosfera: a mudança de irradiância inteira é
entregue ao condensador de entrada de uma vez. Com uma rampa à taxa mais dura de toda a matriz de
ensaios — 5% por 10 ms, que é um bordo de nuvem — **o pico é de 14.393 A**.

| Estímulo | Pico | Da margem 14 → 22 A |
|---|---|---|
| Degrau instantâneo | 19.763 A | 72% |
| **Rampa a 5%/10 ms** | **14.393 A** | **4.9%** |

**Ou seja: a margem não é "quase toda consumida" num transitório fisicamente possível.** É consumida
a 72% por um estímulo que não existe. A margem continua a justificar-se, mas o argumento honesto é
que ela cobre o caso idealizado com folga, não que seja apertada.

`[I]` **Uma lacuna a fechar antes do bring-up.** O trip por hardware **não está modelado no HITL**: o
`hal_fault_active()` devolve sempre falso e o supervisor não compara o `i_out` com o `I_TRIP_A`.
Portanto nada do que está escrito acima foi verificado ponta a ponta com o firmware a reagir ao
trip — só a corrente foi medida, não a resposta a ela.

---

# PARTE J — O layout, e porque é metade do projeto

O esquemático diz *o que liga a quê*. O layout diz *onde fica cada coisa no cobre*. Em eletrónica
de potência, uma placa com esquemático certo e layout errado não funciona.

## J.1 O laço de comutação, a regra que não se recupera

Quando o Q1 desliga e o Q2 liga, a corrente deixa de vir da entrada e passa a vir da massa, em
nanossegundos. O laço formado pelos condensadores de entrada e pelos dois MOSFETs vê **14 A a
mudar em ~20 ns**:

```
di/dt = 14 A / 20 ns = 7 × 10⁸ A/s
```

Qualquer laço de corrente tem indutância, e a tensão aos seus terminais é `V = L · di/dt`.
Portanto **cada nanohenry produz 0.7 V de pico**.

Os MOSFETs são de 100 V e a entrada chega a 64 V. **Sobram 36 V.** Um laço mal desenhado com
20 nH come 14 V só de indutância, mais o ringing por cima.

A indutância de um laço escala com a área que ele encerra. Daí a regra: **os cerâmicos de alta
frequência a milímetros dos pads dos MOSFETs.**

**Resultado medido nesta placa: área de laço de 30 mm²**, contra um alvo de 60 e um ideal de 40.

## J.2 O retorno segue o caminho de menor impedância, não o mais curto

Este é o princípio que a maioria não interioriza, e é o que faz o plano de massa valer mais que
qualquer truque de roteamento.

Em corrente contínua o retorno espalha-se pelo caminho de menor **resistência**. Mas acima de uns
poucos kHz, a impedância é dominada pela **indutância**, e o caminho de menor indutância é o que
encerra menos área com o caminho de ida.

Consequência: numa placa com plano de massa contínuo, **a corrente de retorno flui no plano
diretamente por baixo da pista**, seguindo o traçado dela mesmo que isso seja um desvio absurdo.
Faz isso sozinha, porque é o mínimo de energia.

Três consequências práticas:

1. **Uma fenda no plano é um desastre.** O retorno tem de a contornar e a área do laço
   multiplica-se. Por isso a camada 2 não pode ter uma única pista.
2. **A espessura do dielétrico entre L1 e L2 importa mais que a geometria horizontal.** Quanto
   mais perto o retorno estiver do caminho de ida, menor a área. **Esta placa tem 0.109 mm**,
   especificado por contrato com a JLCPCB.
3. **Uma via num sinal rápido interrompe o retorno.** Daí a regra de pôr uma via de massa ao lado.

## J.3 O stackup

```
L1 Top          1 oz    ← componentes, potência, sinais rápidos
   prepreg 0.109 mm     ← o número que mais importa
L2 GND          1 oz    ← plano contínuo, sem uma única pista
   core FR-4 1.1 mm
L3 Power_Signal 1 oz    ← rails auxiliares, PWM (blindados pelo plano acima)
   prepreg 0.109 mm
L4 Bottom       1 oz    ← retorno em paralelo, componentes, sinais
```

## J.4 O que ficou na face inferior, e porquê

Esta placa usa as duas faces de forma deliberada:

| Componente | Onde | Porquê |
|---|---|---|
| C31, C32, C33, C45 | sob o par Q1/Q2 | encurtam o laço de comutação |
| U2A | sob o R29 | par Kelvin passa a ser vias diretas, poucos mm em vez de 25 |
| U2B | sob o R30 | idem |
| R11, R13 | sob os pinos 5/6 do U1 | laço de pull-down mínimo |
| Divisores e filtros RC | sob o U3 | encurtam nós de alta impedância |

## J.5 Onde amplificar: a regra que decide meia placa

Duas pessoas olham para o mesmo sinal e discordam sobre onde pôr o amplificador. A regra que
decide é a **relação sinal-ruído**, governada pela amplitude e pela impedância da fonte:

| Sinal | Amplitude | Impedância | Tolera comprimento? |
|---|---|---|---|
| Par Kelvin do R29 | **32 mV** | ~5 mΩ | **não** |
| Par Kelvin do R30 | **28 mV** | ~2 mΩ | **não** |
| Saída do INA240 | 1.4 a 2.2 V | <1 Ω, tamponada | sim |
| Nó `V_PV_SNS` | 2.3 V | **9.5 kΩ** | **não** |
| Pista de VIN até ao divisor | 48 V | fonte de potência | sim |

Repara que as conclusões são geometricamente opostas e o princípio é o mesmo. Daí: **INA240 no
shunt, divisores no MCU.**

## J.6 Os pontos de prova

Sete janelas na máscara de solda, sem componentes:

| Janela | Sobre | Para quê |
|---|---|---|
| 1 a 4 | PV+, GND, VBUS+, GND junto aos terminais | Kelvin de tensão, para medir eficiência |
| 5 | GND ao lado do TP1 | **massa curta de sonda** |
| 6 e 7 | GATE_L e GND ao lado | medir o degrau de Miller no Vgs do Q2 |

**A janela 5 é a mais importante.** Sem retorno curto de sonda, o ringing que medires no nó de
comutação é em boa parte criado pela malha da ponta de prova, e tomarias decisões de snubber com
base num artefacto de medição.

**Nota:** o Vgs do Q1 é referido ao SW, não ao GND. Ligar a massa de uma sonda normal ao SW
curto-circuita o nó de comutação à massa da bancada. Só o par do GATE_L é mensurável com sonda
normal.

---

# PARTE K — As armadilhas que este projeto apanhou

Vale a pena listá-las, porque cada uma teria custado uma revisão de placa.

| # | Armadilha | Como se apanhou |
|---|---|---|
| 1 | **INA240A3 satura a 16.5 A**, abaixo do trip de 22 A | conta de headroom |
| 2 | **INA240 TSSOP e SOIC têm pinos em ordem diferente** | verificação pino a pino contra datasheet |
| 3 | **Shunt de entrada saturava o ADC** | corrigido de outro valor para 5 mΩ |
| 4 | **C1 tem de ser de 100 V**, não 50 V como os outros treze | varredura de tensão nominal contra a tensão do nó |
| 5 | **Bootstrap de 1 µF**, dez vezes acima da gama TI | leitura da tabela do datasheet |
| 6 | **LED do PGOOD ao contrário**, nunca podia acender | comparação com o outro LED do mesmo footprint |
| 7 | **Regras de DRC a apontar para classes de net que não existiam** | as "0 violações" eram vazios, não aprovação |
| 8 | **Ferrite a ressoar a 152 kHz** no rail do VREF+ | conta de LC com a indutância do ferrite |
| 9 | **Fator de packing de 0.83 escondia temperatura e contava o MPPT duas vezes** | auditoria do modelo |
| 10 | **Margem de 0.01 no duty mínimo comandava 20 a 28 A** e fazia o arranque a frio falhar sempre | simulação de arranque a frio |
| 11 | **A justificação do bootstrap invocava um pico de inrush que não depende da capacidade** | auditoria deste guia |

**A lição transversal:** um campo que existe pode estar certo e parecer errado, e vice-versa. O
que resolve é ir à **geometria física** ou à **referência do fabricante**, nunca ao campo de
texto do projeto.

---

# PARTE L — Números de referência

| Grandeza | Valor |
|---|---|
| Entrada / saída | 48 V (64.3 V Voc a −20 °C) / 24 V |
| Frequência de comutação | 100 kHz |
| Corrente nominal / trip | 14 A / 22 A |
| Ripple do indutor | 2.55 A p-p |
| Irms no Cin (pior caso, D=0.5) | 7.0 A |
| Cin efetivo | ~128 µF |
| Q1/Q2 | ISC027N10NM6, 100 V, 2.7 mΩ máx, Qg 58 nC |
| L2 | 47 µH, DCR 11.8 mΩ, I_R 19.3 A, I_SAT 32.3 A |
| Shunts | R29 = 5 mΩ (entrada), R30 = 2 mΩ (saída) |
| Ganho dos INA240 | 50 |
| Sinal Kelvin | 32 mV (entrada), 28 mV (saída) |
| Orçamento térmico | ~5.0 W total, L2 ~2.3 W |
| Limites de temperatura | L2 **125 °C**, Q1/Q2 **175 °C** de junção (datasheets) |
| Área do laço de comutação | **30 mm²** |
| Margem do duty mínimo | **zero**, ver F.3 |
| PCB | 100 × 100 mm, 4 camadas, prepreg L1-L2 de 0.109 mm, ENIG |

---

## Se só memorizares seis coisas

1. **A placa existe para forçar o painel a operar no MPP**, não só para converter tensão.
2. **O laço de comutação é a única regra de layout que não se recupera** depois de fabricar. Cada
   nanohenry vale 0.7 V de pico e só tens 36 V de margem.
3. **A corrente de retorno flui no plano por baixo da pista de ida.** Daí o plano sem fendas e o
   dielétrico fino.
4. **Kelvin: mede-se no elemento, não na pista.** Ligar ao sítio errado dá 30% de erro na medição
   que é o entregável central da bancada.
5. **O duty mínimo não leva margem.** Um limite em `V_bus/V_pv + margem` comanda corrente, e um
   ponto percentual de duty são vinte amperes.
6. **A amostragem do ADC tem de ser síncrona com o HRTIM.** O ripple de 2.55 A não é filtrado, e
   não pode ser, porque o mesmo nó alimenta o trip.
