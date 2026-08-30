# O controlo do PDU v1 — guia completo, do zero

**Versão:** 5, 15 de agosto de 2026. Substitui a v4.
**Estado:** modelo CV fechado, **`KI_CC` confirmado por HITL com firmware real**. A camada de
controlo está implementada, verificada contra este modelo, e exercitada contra uma planta
não-linear.

**Revisto a 15 de agosto, com duas correções.** O teste (e) do HITL correu e o `KI_CC` não foi
contrariado (K.5) — mas a corrida encontrou dois defeitos noutro sítio. E a limitação do planalto do
P&O (L.2.1) **eram dois fenómenos tratados como um**: o caso de potência nula foi corrigido, o
planalto real continua aberto.

**Alteração importante desta versão:** o limite inferior de duty tinha uma margem de 0.01 que
provocava falha do arranque a frio em todas as condições testadas. Passa a zero. Ver K.8.

Este documento deriva o controlo desde a física até aos ganhos finais. Não assume conhecimento
de teoria de controlo além de saber o que é uma derivada. Inclui a justificação de **porque não
se usou LQR**, que é uma pergunta legítima e tem resposta.

---

## Índice

| Parte | Assunto |
|---|---|
| **A** | O que há para controlar, e porquê |
| **B** | As três escalas de tempo |
| **C** | As equações diferenciais, do balanço de energia |
| **D** | Linearização: porquê e como |
| **E** | Espaço de estados |
| **F** | A função de transferência |
| **G** | O que a planta faz, fisicamente |
| **H** | Porque não LQR (nem pole placement, nem PID clássico) |
| **I** | O compensador: integrador e notch |
| **J** | O seletor de mínimo CV/CC |
| **K** | O anti-windup, e o erro que quase passou |
| **L** | A camada MPPT: o P&O |
| **M** | Os resultados, com números |
| **N** | O que fica em aberto |
| **O** | Constantes numa página |

---

# PARTE A — O que há para controlar, e porquê

## A.1 A variável manipulada

Só há uma: o **duty cycle** `d`, a fração de tempo em que o MOSFET de cima está ligado. É o único
parâmetro que o firmware pode mexer.

Tudo o resto é consequência: a tensão do painel, a corrente do indutor, a potência colhida.

## A.2 As variáveis a regular, e o conflito entre elas

Há **duas**, e é aí que o problema fica interessante.

**Tensão do painel `V_pv`.** É esta que decide onde ficas na curva do painel, e portanto quanta
potência colhes. O MPPT diz qual deve ser o alvo.

**Corrente do indutor `i_L`.** Tem de ficar abaixo de 14 A, senão os componentes aquecem demais.

Estas duas coisas **entram em conflito**. Se o sol aumentar, o MPPT pede mais corrente para
colher mais, mas o limite de 14 A diz que não. Alguém tem de arbitrar.

## A.3 A arquitetura em três camadas

```
┌───────────────────────────────────────────────────────────┐
│  MPPT (P&O)               a cada 10 ms                    │
│  procura o V_pv que maximiza a potência                   │
│  saída: V_pv*                                             │
└──────────────────────┬────────────────────────────────────┘
                       ▼
┌───────────────────────────────────────────────────────────┐
│  Malhas de regulação      a cada 100 µs                   │
│                                                           │
│    CV: regula V_pv → V_pv*     ─┐                         │
│                                 ├─ min() ─► d             │
│    CC: limita i_L ≤ 14 A       ─┘                         │
└──────────────────────┬────────────────────────────────────┘
                       ▼
┌───────────────────────────────────────────────────────────┐
│  HRTIM + trip por hardware    100 kHz / < 1 µs            │
│  gera o PWM, corta em 22 A sem passar pelo software       │
└───────────────────────────────────────────────────────────┘
```

---

# PARTE B — As três escalas de tempo

Esta separação é o que torna o problema tratável, e vale a pena perceber porquê.

| Camada | Período | Frequência | Como se modela |
|---|---|---|---|
| Comutação | 10 µs | 100 kHz | **não se modela**, faz-se a média |
| Malhas de regulação | 100 µs | 10 kHz | modelo médio, contínuo |
| MPPT (P&O) | 10 ms | 100 Hz | camada discreta por cima |

## B.1 O modelo médio, e porque é legítimo

Dentro de um ciclo de comutação a tensão no indutor salta entre dois valores. Modelar isso
exatamente daria um sistema comutado, muito mais difícil de analisar.

Mas as malhas de regulação correm 10 vezes mais devagar que a comutação, e o crossover das malhas
anda pelos 100 Hz, ou seja **mil vezes abaixo** dos 100 kHz. A essa escala, o que importa é a
média, não os pulsos.

**O modelo médio substitui os pulsos pelo seu valor médio ponderado pelo duty.** É válido para
dinâmicas bem abaixo da frequência de comutação, e a regra prática é ficar abaixo de `fsw/10`.
Com crossover a 100 Hz e fsw a 100 kHz, tens três ordens de grandeza de folga.

## B.2 A bateria a duas escalas

Um detalhe que confunde: a bateria aparece em dois modelos completamente diferentes.

**Na malha de controlo** (milissegundos): fonte de tensão fixa mais resistência interna. O SoC não
muda nesse tempo.

**No modelo de energia** (horas e dias): contagem de Coulomb, com `dSoC/dt = −I/Q` e tensão lida
de uma tabela OCV(SoC).

Desacoplam-se por escala de tempo e nunca se falam. Não é inconsistência, é decomposição correta.

---

# PARTE C — As equações diferenciais

Vamos derivá-las do zero, a partir de conservação de carga e da lei de Faraday.

## C.1 O nó de entrada

O condensador de entrada `Cin` recebe corrente do painel e cede corrente ao conversor.

```
        i_pv(V_pv)          d · i_L
   ────────────────►  ●  ────────────►
                      │
                    ═══ Cin
                      │
                     GND
```

A corrente que o conversor puxa **em média** é `d · i_L`: o MOSFET de cima só conduz durante a
fração `d` do ciclo, e quando conduz passa lá a corrente do indutor.

A lei do condensador é `i = C · dV/dt`. A corrente líquida que entra no condensador é a do painel
menos a que sai:

```
        dV_pv
  Cin · ───── = i_pv(V_pv) − d · i_L                          (1)
          dt
```

Repara que `i_pv` depende de `V_pv`. **É a curva do painel**, e é aqui que a não-linearidade
entra.

## C.2 O indutor

A lei do indutor é `V_L = L · di/dt`. A tensão média aos terminais do indutor é a tensão média no
nó SW menos a tensão de saída, menos a queda na resistência série:

```
        di_L
  L  ·  ──── = d · V_pv − V_bus − R_L · i_L                    (2)
         dt
```

O `d · V_pv` é a tensão média no nó SW: durante a fração `d` do ciclo o nó está a `V_pv`, no resto
está a zero.

## C.3 O que é o `R_L`

**Não é só o DCR do indutor.** É a resistência série de **todo o caminho** por onde a corrente do
indutor passa:

| Contribuição | Valor |
|---|---|
| DCR do L2 a ~80 °C | 14.6 mΩ (11.8 a 20 °C, com coeficiente do cobre) |
| Shunt de saída R30 | 2.0 mΩ |
| Rds_on dos MOSFETs, ponderado pelo duty | 4.5 mΩ a quente |
| Cobre e vias | 2.0 mΩ |
| **Total** | **23.1 mΩ** (banda 21.6 a 26.0) |

Isto foi um erro real do projeto: durante uma sessão usou-se apenas o DCR de 11.8 mΩ, o que
subestimou o amortecimento por um fator de dois. **O `R_L` é o parâmetro que fixa o
amortecimento**, e um erro nele muda diretamente o pico de ressonância.

## C.4 As duas equações, juntas

```
  Cin · dV_pv/dt = i_pv(V_pv) − d · i_L
  L   · di_L/dt  = d · V_pv − V_bus − R_L · i_L
```

**Duas equações diferenciais de primeira ordem, acopladas, com uma entrada `d`.** É todo o sistema.

Repara nas duas fontes de não-linearidade: o `i_pv(V_pv)`, que é a curva do painel, e os produtos
`d · i_L` e `d · V_pv`, que multiplicam a entrada por um estado.

---

# PARTE D — Linearização

## D.1 Porque é preciso

As ferramentas de controlo clássico (Bode, margens de fase e ganho) só se aplicam a sistemas
lineares. As equações acima não são.

A saída é linearizar em torno de um ponto de operação: escrever cada variável como um valor
constante mais um pequeno desvio, e desprezar os produtos de desvios.

## D.2 Notação

```
V_pv = V0 + Ṽ        onde V0 é o valor no ponto de operação
i_L  = iL0 + ĩ       e o til marca o pequeno desvio
d    = d0 + d̃
```

No ponto de operação, o sistema está em equilíbrio, portanto as derivadas são zero:

```
i_pv(V0) = d0 · iL0
d0 · V0  = V_bus + R_L · iL0
```

Da segunda, desprezando a queda resistiva: **`d0 ≈ V_bus / V0`**. É a relação do buck.

## D.3 A curva do painel, linearizada

Perto do ponto de operação, a curva do painel aproxima-se pela sua tangente:

```
i_pv(V_pv) ≈ i_pv(V0) − g · Ṽ            onde   g = −di_pv/dV_pv > 0
```

**O `g` é a condutância incremental do painel**, e o seu valor muda drasticamente ao longo da
curva. É a chave para perceber o comportamento do sistema:

| Ponto | `g` | O painel comporta-se como |
|---|---|---|
| perto de Voc | **~1.0 S** | fonte de tensão (curva quase vertical) |
| MPP | 0.12 S | intermédio |
| perto de Isc | **~0.005 S** | fonte de corrente (curva quase horizontal) |

## D.4 As equações linearizadas

Substituindo e desprezando os produtos de desvios (`d̃ · ĩ` e `d̃ · Ṽ`, que são de segunda ordem):

```
  Cin · dṼ/dt = −g · Ṽ − d0 · ĩ − iL0 · d̃

  L   · dĩ/dt = d0 · Ṽ − R_L · ĩ + V0 · d̃
```

**Duas equações lineares.** A partir daqui a teoria clássica aplica-se.

---

# PARTE E — Espaço de estados

## E.1 A forma matricial

Definindo o vetor de estado `x = [Ṽ, ĩ]ᵀ` e a entrada `u = d̃`:

```
  dx/dt = A·x + B·u
      y = C·x + D·u
```

Com:

```
        ┌                    ┐              ┌            ┐
        │  −g/Cin   −d0/Cin  │              │  −iL0/Cin  │
   A =  │                    │        B  =  │            │
        │   d0/L    −R_L/L   │              │    V0/L    │
        └                    ┘              └            ┘

   C = [ 1   0 ]        D = 0
```

O `C = [1 0]` diz que a saída medida é `V_pv`. É essa que a malha CV regula.

## E.2 A leitura física de cada elemento

| Elemento | Significado |
|---|---|
| `−g/Cin` | o painel amortece o próprio nó: mais `g` significa mais rigidez de tensão |
| `−d0/Cin` | mais corrente de indutor descarrega o condensador de entrada |
| `d0/L` | mais tensão de painel faz subir a corrente do indutor |
| `−R_L/L` | perdas resistivas amortecem a corrente |
| `−iL0/Cin` | **aumentar o duty puxa mais corrente e baixa `V_pv`** |
| `V0/L` | aumentar o duty aplica mais tensão ao indutor |

O sinal negativo em `B(1)` é o que faz a planta ter **ganho DC negativo**: mais duty dá menos
tensão de painel. É contra-intuitivo mas é físico, e obriga a inverter o sinal na realimentação.

## E.3 O que os polos dizem

O polinómio característico é `det(sI − A)`:

```
  s² + (g/Cin + R_L/L)·s + (g·R_L + d0²)/(L·Cin) = 0
```

Comparando com a forma canónica `s² + 2ζωn·s + ωn²`:

```
        ┌──────────────────
        │ g·R_L + d0²
  ωn =  │ ───────────           e como g·R_L ≪ d0²:      ωn ≈ d0 / √(L·Cin)
       ╲│   L·Cin
```

**A frequência de ressonância depende do duty**, e é a razão de metade das dificuldades do
projeto:

```
fn = d0 / (2π·√(L·Cin))
```

| Ponto | `d0` | `fn` |
|---|---|---|
| perto de Voc (V0 = 58 V) | 0.41 | **848 Hz** |
| MPP (V0 = 48 V) | 0.50 | **1026 Hz** |
| baixa tensão (V0 = 36.5 V) | 0.66 | **1349 Hz** |
| perto de Isc (V0 = 26 V) | 0.93 | **1901 Hz** |

**A ressonância varia por um fator de 2.2 ao longo do envelope de operação.** Qualquer filtro
fixo só pode estar centrado num ponto.

E o amortecimento:

```
        Cin·R_L + g·L
  ζ = ──────────────────────
      2·√(L·Cin·(g·R_L + d0²))
```

Repara que tem **dois termos no numerador**, e qual domina muda ao longo da curva:

| Ponto | ζ com `R_L` = 23.1 mΩ | Quem amortece |
|---|---|---|
| perto de Voc | 0.73 | o `g·L`: o painel é rígido e amortece sozinho |
| MPP | 0.10 | ambos |
| baixa tensão | 0.06 | sobretudo o `R_L` |
| perto de Isc | **0.023** | **só o `R_L`** |

Perto de Isc, `g → 0` e o painel deixa de amortecer. **O `R_L` é o único amortecimento que
existe.** É por isso que o erro de o subestimar teve consequências.

---

# PARTE F — A função de transferência

## F.1 A derivação

De `P(s) = C·(sI − A)⁻¹·B`, com um pouco de álgebra:

```
                −[ d0·V0 + iL0·(L·s + R_L) ]
  P(s) = ────────────────────────────────────────────
         L·Cin·s² + (Cin·R_L + g·L)·s + (g·R_L + d0²)
```

## F.2 O ganho DC

Pondo `s = 0`:

```
             d0·V0 + iL0·R_L
  |P(0)| = ───────────────────
              g·R_L + d0²
```

O denominador é dominado por `d0² = (V_bus/V0)²`, portanto o ganho DC **varia como `1/d0²`**:

| Ponto | `d0` | `\|P(0)\|` aproximado |
|---|---|---|
| perto de Voc | 0.41 | ~24 |
| MPP | 0.50 | ~96 |
| baixa tensão | 0.66 | ~55 |
| perto de Isc | 0.93 | ~28 |

Com ganho de compensador fixo, **o crossover varia na mesma proporção**. Volta a isto na Parte M.

## F.3 A versão com o damper

Quando se acrescenta o ramo RC de amortecimento (C42 + R33, ambos DNP), o termo `s·Cin` do
denominador é substituído pela admitância do banco:

```
                     s·Cd
  Y(s) = s·Cin + ──────────────
                 1 + s·Rd·Cd
```

E o denominador passa a `(Y(s) + g)·(L·s + R_L) + d0²`. É de terceira ordem.

---

# PARTE G — O que a planta faz, fisicamente

Antes de projetar o controlador, vale a pena ter intuição do que está a acontecer.

## G.1 O sinal negativo

Aumentar o duty faz o conversor puxar mais corrente do painel. Mais corrente puxada faz a tensão
do painel descer, porque estás a andar para a esquerda na curva I-V.

**Mais duty, menos tensão.** É a razão do sinal negativo, e obriga a realimentação negativa a ser
implementada com o sinal invertido.

## G.2 A ressonância

O `L` e o `Cin` formam um circuito ressonante. Quando perturbas o duty, a energia oscila entre o
campo magnético do indutor e o campo elétrico do condensador, e essa oscilação amortece-se pelas
perdas resistivas.

A frequência dessa troca é a `fn`. O `d0` aparece na fórmula porque o duty determina o
acoplamento efetivo entre os dois.

## G.3 Porque os extremos são diferentes

**Perto de Voc**, o painel é uma fonte de tensão rígida. Se tentares mexer no `V_pv`, ele resiste.
Isso amortece a ressonância naturalmente (ζ = 0.73, praticamente sem pico).

**Perto de Isc**, o painel é uma fonte de corrente. Deixa a tensão fazer o que quiser, e a
ressonância fica quase sem amortecimento (ζ = 0.023, pico de 27 dB).

**A planta muda de carácter ao longo da curva**, e isso é o problema central do projeto de
controlo aqui.

---

# PARTE H — Porque não LQR

Esta é uma pergunta legítima, sobretudo porque **medes ambos os estados** (`V_pv` no PA3 e `i_L`
indiretamente pelo `i_out` no PA1). Se tens realimentação de estado completa, o LQR é o método
óbvio. Não foi usado, e há razões.

## H.1 O que o LQR faz

O LQR encontra a matriz de ganho `K` que minimiza um custo quadrático:

```
  J = ∫ ( xᵀ·Q·x + uᵀ·R·u ) dt
```

e a lei de controlo é `u = −K·x`. É elegante, tem solução analítica, e garante estabilidade.

## H.2 As cinco razões pelas quais não serve aqui

**1. Não tem ação integral.** O LQR puro dá erro estacionário não nulo. Para um regulador de
tensão isso é inaceitável: querias `V_pv = V_pv*` exatamente, não aproximadamente. A correção é
aumentar o estado com o integral do erro (LQI), o que acrescenta um estado e complica o problema
sem resolver os pontos seguintes.

**2. O `Q` e o `R` não têm significado físico.** Trocas um problema de afinação (escolher ganho e
notch, onde cada parâmetro tem interpretação direta) por outro (escolher `Q` e `R`, onde não tem).
Num relatório, "escolhi `Q = diag(1, 0.01)` porque funcionou" é bastante pior de defender que
"pus o crossover a 100 Hz porque o P&O corre a 100 Hz e a malha tem de assentar antes".

**3. A planta muda drasticamente ao longo do envelope.** Um LQR projetado no MPP não tem qualquer
garantia perto de Isc, onde o ganho DC muda 3.4 vezes e a ressonância se desloca 875 Hz. Terias de
fazer gain scheduling, ou seja projetar em vários pontos e interpolar, que é precisamente a
complexidade que a decisão de ganho fixo evitou.

**4. E a razão principal: o problema não é regulação, é arbitragem.** O LQR dá **uma** lei linear.
O teu problema tem dois objetivos que competem (seguir o MPP, e não passar de 14 A), e a
arbitragem entre eles é intrinsecamente não-linear: *ganha quem pedir menos duty*. Não existe
matriz `K` que exprima isso. Terias LQR mais uma camada de lógica por cima, e a camada por cima é
que decide o comportamento.

**5. As garantias de robustez do LQR evaporam-se na prática.** O LQR com realimentação de estado
completa tem margens garantidas (60° de fase, ganho infinito). Essas garantias **não sobrevivem** à
introdução de um observador, nem de atraso de transporte. Tens 100 µs de atraso de um ciclo de
controlo, e o `i_L` é inferido do `i_out` filtrado.

## H.3 E porque não pole placement

Mesmas objeções 3 e 4, mais uma: colocar polos exige escolher onde, e essa escolha não tem
critério natural aqui. O controlo clássico dá-te margens de fase e de ganho, que **são
diretamente mensuráveis na bancada** com um analisador de resposta em frequência. Um relatório
que diz "margem de fase medida de 78° contra 80° previstos" é verificação; um que diz "os polos
ficaram onde eu os pus" não é.

## H.4 O que se fez em vez disso

**Loop shaping clássico SISO**, com duas malhas independentes e arbitragem por seletor de mínimo:

- compensador **integrador puro** mais **notch** fixo
- **ganho fixo**, sem gain scheduling, justificado por análise em todo o envelope
- arbitragem CV/CC por `min()`, com anti-windup por capping
- camada MPPT discreta por cima

É mais simples, cada parâmetro tem interpretação física, e tudo o que foi projetado é mensurável.

**Contra-argumento honesto:** se o sistema tivesse mais estados acoplados, ou se a especificação
exigisse otimização explícita de um compromisso, o LQR seria a escolha certa. Com dois estados,
um objetivo dominante e uma restrição, o controlo clássico é adequado e mais defensável.

---

# PARTE I — O compensador

## I.1 Integrador puro

```
              KI
  C(s)  =  ──────
              s
```

**Porquê um integrador e não um PI ou PID:**

*O integrador é obrigatório.* Sem ele há erro estacionário, e o MPPT depende de o `V_pv` chegar
exatamente ao alvo. Um erro de 0.5 V no MPP custa potência.

*O termo proporcional não é necessário.* Com um integrador puro, a fase começa em −90° e a planta
acrescenta pouco até bem depois do crossover. As margens de fase saem entre 67 e 87°, ou seja
folgadíssimas. Um termo proporcional adicionaria velocidade mas também ganho na banda da
ressonância, que é exatamente onde não a queres.

*O termo derivativo seria contraproducente.* Amplifica ruído, e tens um sinal de ripple de 2.55 A
p-p e um ADC de 12 bits.

## I.2 O ganho KI

Ancorado no crossover:

```
  KI = 2π · fc_alvo / |P(0)|_MPP = 2π × 100 / 96 = 6.544
```

**Porquê 100 Hz:** o P&O corre a 100 Hz. Se a malha não assentar antes de o P&O perturbar
outra vez, o P&O mede uma potência que ainda não estabilizou e decide mal. **O crossover é
escolhido pelo período do MPPT**, não por gosto.

## I.3 O notch

```
             s² + 2·ζz·ωn·s + ωn²
  N(s) = ───────────────────────────      com f0 = 1040 Hz, ζz = 0.010, ζp = 0.20
             s² + 2·ζp·ωn·s + ωn²
```

Um notch tem zeros pouco amortecidos e polos amortecidos à mesma frequência. Resultado: corta
fortemente numa banda estreita e deixa o resto quase intacto.

Está centrado a **1040 Hz, que é a ressonância no MPP**. Como a ressonância se move de 848 a
1901 Hz, **só é eficaz perto do MPP**. Nos extremos, a estabilidade vem do rolloff do integrador,
não do notch.

### I.3.1 A armadilha da discretização, que só apareceu ao implementar

`[F]` **Discretizar por Tustin sem pré-distorção da frequência põe o nulo no sítio errado, e isso
não é detalhe.**

A 10 kHz de amostragem, a distorção do mapa bilinear é de cerca de 4%, o que colocaria o nulo a
**~1080 Hz em vez de 1040**. Num notch largo seria irrelevante. Este não é largo: com `ζz = 0.010`
a largura é da ordem de `2·ζz·f0 ≈ 21 Hz`.

Um desvio de 40 Hz **falha o alvo por completo** — ficarias com uma secção de segundo grau a
consumir ciclos a cada período de controlo e a não cortar nada, sem qualquer sintoma visível.

```
  ω0_prewarp = (2/Ts) · tan(π · f0 · Ts)     e usar este ω0 nos coeficientes
```

**Verificado no firmware:** o teste varre o filtro discreto de 900 a 1200 Hz e confirma o nulo a
1040 Hz com 26 dB de atenuação. Sem pré-distorção, a 1080 Hz a atenuação seria de 13.75 dB, ou seja
metade, no sítio errado.

Numericamente é seguro em precisão simples: os polos ficam a raio 0.877 e os zeros a 0.993,
nenhum perto do círculo unitário ao ponto de haver problema.

## I.4 O que a malha inclui, no total

```
  L(s) = −C(s) · P(s) · N(s) · H(s) · e^(−s·Td)
          ▲       ▲       ▲      ▲        ▲
          │       │       │      │        └─ atraso de 100 µs (um ciclo de controlo)
          │       │       │      └────────── polo do sensor a 1672 Hz (divisor RC)
          │       │       └───────────────── notch a 1040 Hz
          │       └───────────────────────── planta
          └───────────────────────────────── integrador (o sinal inverte porque P(0) < 0)
```

**O polo do sensor esteve ausente do modelo durante meses.** Vem do divisor de tensão do painel:
9.52 kΩ de Thévenin com o condensador de 10 nF. Custa 1 a 4 graus de margem de fase, ou seja é
inofensivo, mas o modelo estava incompleto sem ele.

---

# PARTE J — O seletor de mínimo CV/CC

## J.1 O problema da arbitragem

Duas malhas, cada uma com o seu integrador, cada uma a produzir um candidato a duty:

```
  d_CV  ← malha de tensão, quer seguir o MPP
  d_CC  ← malha de corrente, quer manter i_L ≤ 14 A
```

Qual se aplica?

## J.2 A regra

```
  d = min(d_CV, d_CC)
```

**Ganha quem pedir menos duty.** A lógica: mais duty puxa mais corrente. Se a malha de corrente
quer menos duty que a de tensão, é porque está a limitar, e o limite tem prioridade.

## J.3 Porque `min()` e não um `if/else`

Uma implementação com `if (corrente > limite) usar_CC(); else usar_CV();` tem uma **decisão
discreta**. Perto do limiar, ruído no sensor faz o sistema saltar entre modos a cada ciclo, o que
se chama chattering.

O `min()` é uma função contínua: no ponto de transição, os dois candidatos são iguais, portanto a
saída é a mesma qualquer que seja o ramo. **A transição é suave por construção.**

## J.4 A nuance que o projeto descobriu

Havia uma afirmação anterior de que, por não ter decisão discreta, o `min()` **eliminava** o
chattering. Isso está errado, e foi apanhado por simulação.

**A ausência de `if` não garante ausência de chattering.** O que importa é o que se faz ao
integrador da malha inativa, e é o tema da parte seguinte.

---

# PARTE K — O anti-windup, e o erro que quase passou

## K.1 O que é windup

Enquanto a malha CC está a limitar, a malha CV continua a ver erro (o `V_pv` não está no alvo) e
continua a integrar. O integrador dela cresce sem limite.

Quando a limitação acabar e a CV retomar, o integrador está saturado num valor absurdo e o
sistema dá um salto violento. É o windup clássico.

## K.2 A solução que não funciona: parking bumpless

A ideia intuitiva: reconstruir o integrador inativo para o seu candidato igualar o duty aplicado.
Assim a transição é perfeitamente suave, sem salto. Chama-se bumpless.

**Foi simulado e falha.** Traçado ciclo a ciclo, o que acontece é:

```
ciclo n:    CC ganha  →  integrador da CV reconstruído para igualar d
ciclo n+1:  os dois candidatos empatam  →  CV ganha por arredondamento
ciclo n+2:  CC volta a ganhar  →  integrador da CV reconstruído outra vez
...
```

**As malhas alternam a cada ciclo, e cada troca reinicia o integrador da CV, que nunca acumula.**
O arranque a frio estagna: o sistema fica preso e nunca chega ao MPP.

É um chattering à cadência do controlo, gerado precisamente pelo mecanismo que devia evitar
saltos.

## K.3 A solução que funciona: capping

```
  integrador_inativo = min(integrador_inativo, d_aplicado + margem)
```

O integrador da malha inativa é **limitado** a um pouco acima do duty aplicado, em vez de ser
reconstruído.

Fica pronto para assumir (está perto do valor certo), nunca faz undercut da malha ativa (está
acima), e **não estagna**, porque continua a poder acumular abaixo do teto.

Detalhe verificado: a margem não é o ingrediente ativo. Varrida de 0.0 a 0.5 com resultado
idêntico. **O que resolve é ser um teto e não uma reconstrução.**

## K.4 O ganho da malha de corrente

Descoberta separada e importante: o **`KI_CC` é o parâmetro crítico do arranque a frio.**

Abaixo de um limiar (entre 0.3 e 1.0 no modelo), o arranque estagna **independentemente da
política de anti-windup**: o candidato de corrente é puxado para baixo, não recupera, e imobiliza
o duty.

Houve uma atribuição errada intermédia, culpando a back-calculation. A matriz de teste mostrou
que a back-calculation funciona bem desde que o `KI_CC` esteja dimensionado. **O parâmetro é o
ganho.**

**Ação de firmware:** dimensionar o `KI_CC` explicitamente para um crossover de CC de ~500 Hz, e
não o escolher por instinto conservador, que é precisamente o que provoca a falha.

**Nota da v4: este limiar foi reproduzido em agosto de 2026 e confirma-se, entre 0.1 e 0.3.** Mas
só é observável com o limite inferior de duty à margem zero. Com a margem de 0.01 que o firmware
tinha inicialmente, o arranque falha a **qualquer** `KI_CC`, de 0.01 a 100, sempre com a mesma
captura de 58.7%. Ver K.8, e `cold_start_analysis.md` para a experiência completa.

`[I]` A conclusão é que a simulação original **não tinha o limite inferior de duty**, o que é
consistente com o `buck_plant.py` existente, que também não o tem. Isso não invalida o resultado
original; invalida a suposição de que continuava a aplicar-se depois de o limite ter sido
acrescentado.

## K.5 O dimensionamento, feito

`KI_CC = ω_c / |∂i_L/∂d|` no crossover, com a **mesma convenção do `KI_CV`**. Ignorando o `Cin`, o
que é válido bem acima da ressonância do nó de entrada:

```
  i_L(s)/d(s) ≈ V_pv / (s·L + R_L)      polo em R_L/L = 491 rad/s ≈ 78 Hz

  |P_i(2π·500)| ≈ V_pv/(ω·L) = 48/(3142 × 47e-6) = 325 A por unidade de duty

  KI_CC = 3142 / 325 = 9.66399
```

**Duas verificações de sanidade:**

1. Fica **uma década acima** do limiar de estagnação de 0.3 a 1.0.
2. Um erro de 5 A produz `Δd = 0.0048` por ciclo, ou seja ~0.05 de duty em 1 ms — consistente com
   a malha CC a engatar em ~1.4 ms.

`[I]` **A convenção de unidades foi confirmada por reprodução.** A função
`anchor_integrator_gain()` do `cv_loop_model.py` devolve `2π·f_c / |P(0)|` e dá 6.5442, que é o
`KI_CV` deste guia. Os ganhos são portanto **em tempo contínuo**, com a planta em unidades físicas
por unidade de duty, e o `KI_CC` está nas mesmas.

**Confiança alta, não certeza.** O script que produziu o limiar de 0.3 a 1.0 não aparece no
repositório — o `buck_plant.py` é a planta, não o controlador. **O teste (e) do HITL é o juiz
final**, e é onde uma discrepância de unidades se manifestaria como estagnação no arranque a frio.

`[F]` **O teste (e) correu a 15 de agosto, e o `KI_CC` não foi contrariado.** O arranque a frio
assenta no ponto de máxima potência com 99.99% de eficiência de tracking em regime, e o valor de
9.66399 não precisou de ajuste. A convenção de unidades está confirmada.

`[I]` **Mas vale registar o que a corrida encontrou em vez disso.** O arranque a frio **estagnava**,
por duas razões, e nenhuma delas tinha relação com o ganho da malha de corrente: a semente do
seguidor estava acima do `Voc` em quase todo o envelope, e a regra de inversão do P&O invertia
também quando a potência era nula dos dois lados. **O juiz absolveu o réu e condenou duas outras
pessoas na sala.**

Isto é informação sobre o método e não só sobre o `KI_CC`: um teste desenhado para validar um
parâmetro pode encontrar defeitos sem relação nenhuma com ele, e é boa razão para o correr mesmo
quando se tem confiança no parâmetro.

## K.6 Uma nota sobre o `V_pv` no numerador

O `V_pv` vai de 35 a 64 V ao longo do envelope, portanto **o crossover da malha CC anda ±30% com o
ponto de operação**.

`[I]` É aceitável, e a razão é de âmbito: **a malha CC é uma proteção, não um regulador de
precisão.** Não há requisito de assentamento a cumprir contra o seguidor, ao contrário da malha CV,
onde o crossover está amarrado ao período do P&O.

## K.7 E um comportamento de arranque que só apareceu ao implementar

`[F]` **Num arranque a frio, o limite inferior de duty domina os primeiros ciclos todos.**

O `d_min` é `V_bus/V_pv`, calculado a cada ciclo — abaixo disso a corrente do indutor inverte e os
sensores unidirecionais ficam cegos. No MPP nominal isso é `24/48.42 = 0.4957`, contra um duty de
operação de 0.5012.

**Meio ponto percentual de duty separa o repouso do funcionamento nominal.** E a baixa irradiância
é pior: a 100 W/m² a diferença é de 0.00056.

Com os integradores a arrancar em zero, o primeiro passo é da ordem de 1e-3. **A malha CV só ganha
autoridade quando o integrador ultrapassar o `V_bus/V_pv`**, e até lá o conversor corre encostado
ao chão.

Isto tem duas consequências: **os dois integradores têm de saturar contra o `d_min`** e não só
contra o `D_MAX`, porque o windup contra o limite inferior é igualmente real e menos óbvio; e o
registo do HITL precisa de assinalar quando o duty está num limite, senão um traço de duty
constante não se distingue de uma malha satisfeita.

## K.8 A margem do limite inferior tem de ser zero

Esta secção regista um defeito de projeto encontrado a 7 de agosto de 2026, e é a alteração mais
importante desta versão.

### O que estava errado

O limite era `d_min = V_bus/V_pv + margem`, com a margem a **0.01**, escolhida como "ponto de
partida folgado, a afinar no HITL".

**Um limite em `V_bus/V_pv + margem` não é um limite, é um comando.** Em regime,
`i_L = (d·V_pv − V_bus)/R_L`, portanto o limite comanda uma corrente de `margem·V_pv/R_L`:

| `V_pv` | Corrente comandada | |
|---|---|---|
| 35 V | 15.2 A | acima do limite de 14 A |
| 48 V | 20.8 A | acima do limite |
| 58 V | 25.1 A | **acima do trip de 22 A** |
| 64 V | 27.7 A | **acima do trip** |

E o limite é aplicado **depois** do seletor de mínimo, portanto sobrepõe-se à malha CC. Em todo o
envelope, o limite comandava mais corrente do que a malha de corrente tinha autorização para
permitir.

### O mecanismo, que é pior que a conta estática

**Há realimentação positiva.** O `d_min` depende do `V_pv`, e subir o duty faz descer o `V_pv`:

```
   duty sobe  →  mais corrente puxada  →  V_pv desce
        ▲                                     │
        └──────  d_min sobe  ←────────────────┘
```

Traçado a 1000 W/m² com a margem a 0.01: o `V_pv` colapsa de 57.3 para 26.8 V em **10 ms**, o duty
satura no `D_MAX`, e fica lá. **A malha CV nunca chega a ter controlo.** Captura final: 58.7%.

### E a margem provoca aquilo que existe para impedir

Quando o colapso leva o `d_min` acima do `D_MAX`, o clamp satura em 0.90, e a corrente em regime
inverte abaixo de `V_bus/0.90 = 26.67 V`. Numa queda brusca de irradiância de 1000 para 100 W/m², a
margem a 0.01 produz **−4.7 A de corrente inversa real**, invisível aos sensores unidirecionais.

`[F]` **A margem que existe para impedir corrente inversa é a causa dela.**

### Porque uma margem fixa não pode funcionar

A condição de sobrevivência é `margem < R_L · i_L,MPP / V_pv`, e o lado direito depende da
irradiância:

| Irradiância | Margem máxima |
|---|---|
| 1000 W/m² | 0.00564 |
| 400 | 0.00225 |
| 100 | **0.00056** |

E a quantização do ADC move o `d_min` em **0.00038** por bit, a 48 V. **A margem admissível a baixa
irradiância é uma vez e meia o passo de quantização.** O intervalo entre "grande que chegue para o
ruído" e "pequena que chegue para não colapsar" está vazio.

### A correção

```
  margem = 0
```

**Não é compromisso, é o valor certo.** O limite não tem de comandar corrente nenhuma — tem só de
impedir que o duty caia abaixo do ponto de corrente nula. Quem comanda a corrente é a malha CV.

E em funcionamento normal **o limite nunca está ativo**: no MPP a duty é 0.5012 e o limite está em
0.4957.

Verificado com ruído até 30 LSB (oito vezes a quantização) sem qualquer corrente inversa, com
`R_L` de 21.6 a 26.0 mΩ, com `V_bus` de 20.0 a 25.2 V, e com irradiância de 50 a 1000 W/m²:
**100% de captura em todos.**

### E o limite continua a ser necessário

Sem limite nenhum, o arranque a frio com `KI_CC = 9.66` tem um pico de corrente de **59.2 A**,
quase três vezes o trip. Com o limite a margem zero, o pico é **12.5 A**.

`[I]` A razão é que o limite dá ao arranque um duty inicial sensato, em vez de o obrigar a subir de
zero enquanto os integradores acumulam. **O limite não é dispensável; era a margem que estava
errada.**

---

# PARTE L — A camada MPPT: o P&O

## L.1 O algoritmo

**Perturb and Observe.** É desarmante de simples:

```
1. mede P = V_pv × I_pv
2. compara com a medição anterior
3. se a potência subiu, continua a andar no mesmo sentido
4. se desceu, inverte o sentido
5. espera Ta e repete
```

Não precisa de saber nada sobre o painel. É subir a colina às cegas, sentindo o declive.

## L.2 Os parâmetros

| Parâmetro | Valor | Justificação |
|---|---|---|
| Período `Ta` | **10 ms** | 5 a 10× mais rápido que a norma da literatura (50 a 100 ms) |
| Passo `ΔV` | **0.25 V** | 0.39% do Voc, dentro da guideline de <1% |

**Porque um `Ta` tão curto:** o caso difícil é a passagem de uma nuvem, com a irradiância a variar
5% em 10 ms. Com um período curto, cada passo vê menos variação de irradiância, portanto o
algoritmo confunde-se menos.

O preço é que o `Ta` fica acoplado à restrição de assentamento da malha. Ver Parte M.

## L.2.1 Dois modos de falha no empate, e só um foi corrigido

`[F]` **A condição de inversão é `p_agora <= p_anterior`, e a igualdade também inverte.**

Perto do pico é o comportamento certo: produz um dither estreito de dois a três passos em vez de
deriva. **Mas onde a potência é plana, a direção inverte a cada passo e a referência oscila entre
dois pontos sem avançar.**

**E há duas situações planas que são fisicamente diferentes, embora o algoritmo não as distinga.**
A v4 deste guia tratava-as como uma só, e a distinção é a parte com valor.

### Potência nula — corrigido a 15 de agosto

No circuito aberto, o limite inferior de duty segura `d·V_pv = V_bus`, portanto a corrente do indutor
é **exatamente zero** e a potência do array é zero. Um empate entre dois zeros não significa "estás
no máximo", significa **"o instrumento não vê nada"**.

`[F]` **Era um defeito grave, e o HITL encontrou-o.** O arranque a frio ficava preso a oscilar entre
dois pontos, e o instante em que se libertava era decidido por arredondamento em vírgula flutuante:
a trama de libertação passava de 6054 para 2727 com uma variação de 0.1% na irradiância, e 1000 e
1001 W/m² libertavam na mesma trama ao dígito. **O tempo de arranque não era uma grandeza de
projeto.**

Na placa, com ruído de ADC em vez de arredondamento determinístico, o empate quebrar-se-ia em
sentidos aleatórios — e podia não quebrar.

A correção é manter o sentido quando **ambas** as leituras estão abaixo de um limiar de potência
indistinguível de zero:

```c
if (p_now > P_ZERO_W || s->p_prev > P_ZERO_W) {
    if (p_now <= s->p_prev) {
        s->direction = -s->direction;
    }
}
```

`P_ZERO_W` é **derivado, não escolhido**: dois LSB de corrente do ADC à tensão do barramento, ou
0.155 W. Abaixo disso, "potência" é indistinguível de zero para o instrumento que a mede.

Depois da correção o arranque é determinista: a corrente flui na trama 1665 a 999, 1000 e 1001 W/m²,
a mesma ao dígito, e a eficiência de tracking em regime assente é 99.99%.

### Planalto real — continua aberto

Ao amanhecer o array dá alguns watts, **muito acima do `P_ZERO_W`**, e a diferença de potência entre
dois passos de 0.25 V cai abaixo do ruído de medição. **Aqui a ambiguidade é genuína:** as duas
potências são reais, quase iguais, e o algoritmo não tem informação para decidir.

`[F]` **Fica registado como limitação conhecida do algoritmo, não como defeito a corrigir**, e o
`test_mppt.c` passou a ter um teste para cada uma das duas situações — o segundo existe precisamente
para não deixar esquecer que fica por resolver.

`[I]` **Correção de referência:** a v4 deste guia dizia que isto é o caso (d) da matriz do HITL. Não
é. O caso (d) é baixa irradiância, e mede outra coisa — a lentidão da malha de tensão, que custa 2.31
pontos percentuais sob a taxa do bordo de nuvem. **O planalto é uma limitação transversal, não um
caso da matriz.**

`[I]` **E a mitigação pertence à bancada, não ao HITL.** No HITL o modelo conhece a curva verdadeira
do array e o lançador já regista a razão entre a potência colhida e o máximo real em cada trama —
portanto a distinção entre convergir para um máximo local e para o global **já está nos dados**, sem
varrimento nenhum. Na bancada a curva é desconhecida, e aí um varrimento de duty é o único modo de a
levantar.

## L.3 O limite fundamental do P&O

O P&O sobe a colina. **Se houver mais que uma colina, ele fica na primeira que encontrar.**

Sob irradiância uniforme a curva P-V tem um único máximo e não há problema. Sob **sombreamento
parcial**, os díodos de bypass criam vários máximos locais, e o P&O pode prender-se no errado.

Isto foi simulado (`pdu_shading.py`) e o resultado está no guia das simulações: com sombra funda,
o P&O captura **42% e perde 58%**. A re-ancoragem não ajuda e a condutância incremental tem o
mesmo problema.

**E há um segundo eixo, acrescentado em agosto de 2026.** A curvatura do perfil da asa faz com que
células em posições diferentes da corda tenham normais diferentes, o que é o mesmo mecanismo de
desajuste em série. Abaixo de ~20° de elevação solar isso é suficiente para disparar os díodos de
bypass. Custa cerca de 4% da colheita anual, e está no `guia_sombreamento_v3.md`, Parte L.

---

# PARTE M — Os resultados

Todos verificados com `R_L = 23.1 mΩ`, notch, polo do sensor e atraso incluídos.

## M.1 Margens

| Ponto | Crossover | Margem de fase | `fn` | `\|L\|` em `fn` |
|---|---|---|---|---|
| MPP | 100.7 Hz | 80.4° | 1026 Hz | −29.9 dB |
| perto de Voc | 129.2 Hz | 66.8° | 848 Hz | −22.9 dB |
| baixa tensão | 57.9 Hz | 84.6° | 1349 Hz | −11.2 dB |
| perto de Isc | 29.3 Hz | 87.4° | 1901 Hz | −13.1 dB |

**O resultado que fecha a questão da estabilidade:** o ganho de malha **decresce
monotonicamente acima do crossover e nunca volta a 0 dB.** Na ressonância vale sempre entre −11 e
−30 dB.

Mesmo no pior caso imaginável (sem notch e com `R_L` pessimista de 18 mΩ), o mínimo é **−7.7 dB**.
Não há problema de margem de ganho em ponto nenhum do envelope.

## M.2 O crossover varia 4.4 vezes

De 29.3 a 129.2 Hz, e é consequência direta do ganho DC variar como `1/d0²`. **Com ganho fixo isto
é inevitável**, e é a razão de a tabela original do documento-base mostrar crossover quase
constante: essa tabela assumia implicitamente gain scheduling.

## M.3 Assentamento contra o período do P&O

| Ponto | Crossover | `ts` a 2% | vs 10 ms |
|---|---|---|---|
| MPP | 100.7 Hz | **5.8 ms** | OK |
| perto de Voc | 129.2 Hz | **3.2 ms** | OK |
| baixa tensão | 57.9 Hz | **10.1 ms** | no limite |
| perto de Isc | 29.3 Hz | **20.8 ms** | excede |

**A malha assenta a tempo no MPP e perto de Voc, e não assenta a baixa irradiância.**

## M.4 A decisão de ganho fixo

`[I]` Confiança alta. **Ganho fixo é adequado, sem gain scheduling.** Três argumentos:

1. A malha é estável em todo o envelope, com margens de fase entre 67 e 87°
2. A energia capta-se sobretudo a irradiância alta, onde a malha assenta a tempo
3. A região lenta é a de baixa irradiância, onde a energia absoluta é pequena

**Se o HITL mostrar que a baixa irradiância importa**, a correção preferida é tornar o período do
P&O dependente do ponto de operação, que é mais simples que gain scheduling e defensável (a baixa
irradiância as condições mudam devagar).

## M.5 O papel do damper, reinterpretado

O ramo C42 + R33 corta o pico da planta em 23 dB:

| Ponto | Pico sem damper | Com damper | Margem de malha sem | com |
|---|---|---|---|---|
| MPP | 13.2 dB | 4.6 | 9.0 dB | 7.6 |
| baixa tensão | 20.3 | 4.7 | 9.5 | 9.2 |
| perto de Isc | **27.2** | **4.4** | 9.5 | 9.5 |

**Corta o pico da planta drasticamente e não melhora a malha em nada.** Faz sentido: a malha já
enterrou a ressonância por rolloff do integrador.

`[I]` Confiança alta: **o valor do damper é contra a interação com a impedância da fonte**, ou
seja o cabo do painel a ressoar com o `Cin`. Não é estabilidade da malha de controlo. Os
datasheets do LM5164 e do MagI3C descrevem exatamente esse caso para entradas com cabo comprido e
só cerâmicos.

A decisão de manter o footprint e comprar as peças continua certa. **A justificação é que muda.**

## M.6 O atraso digital

Uma crítica externa alegou que o atraso de um ciclo de controlo (100 µs) come 36° de margem de
fase e torna o damper uma necessidade física.

**Verificado e incorreto.** Os 36° existem a 1 kHz, mas a margem mede-se no **crossover**, que
anda pelos 100 Hz. Aí o atraso custa **3.6° no MPP e 5.3° perto de Voc**. As margens aguentam.

---

## M.7 As margens são conservadoras, e desde 20 de agosto sabe-se porquê

`[F]` **Este modelo subestima o amortecimento por um fator de 1.7, do lado seguro.**

Apareceu ao reconciliar os polos da planta do HITL com o denominador de `P(s)` deste capítulo. A
planta foi linearizada numericamente — diferenças finitas centradas no ponto de operação, valores
próprios do passo discreto, `ln(λ)/T` para os passar a contínuos — e comparada com

```
L·Cin·s² + (Cin·R_L + g·L)·s + (g·R_L + d0²)
```

| Quantidade | Este modelo | Planta do HITL |
|---|---|---|
| `f_n` a duty 0.512 | 1056.3 Hz | **1082.4 Hz** |
| `ζ` | 0.1102 | **0.1866** |

**A diferença não é erro de nenhum dos dois. É a premissa de barramento rígido.**

À ressonância LC o barramento não é rígido: `1/(ω·C_out)` vale **0.32 Ω** contra `r_batt` de
**0.05 Ω**, portanto a resistência da bateria domina a impedância do nó e o ramo do indutor carrega

```
R_L + r_batt = 23.1 + 50 = 73.1 mΩ
```

São **3.2× mais amortecimento resistivo** do que o `R_L` sozinho. Com o termo aumentado, a mesma
fórmula dá `ζ = 0.1881` contra os 0.1866 medidos — **0.8% de desvio** — e `f_n = 1068.6 Hz` contra
1082.4, **1.3%**.

**E uma terceira concordância, de graça.** A condutância incremental do array no ponto de operação
sai a **0.1235 S** por diferenças finitas sobre a curva que a planta integra, contra os **0.12 S**
que a tabela da Parte M dá para o MPP.

### M.7.1 O que isto muda, e o que não muda

**Não muda nenhuma decisão de projeto.** O ganho fixo continua adequado, o notch continua a ser
seguro e não necessidade, e o damper continua a servir a impedância de fonte.

**Muda o que se pode afirmar sobre as margens.** As de 67 a 87° foram calculadas contra um conversor
menos amortecido do que o real, portanto **são um limite inferior**. Um relatório que as apresente
como estimativas centrais está a subvender-se; apresentá-las como conservadoras, com este número por
trás, é mais forte e mais correto.

### M.7.2 A ressalva, e é a razão de isto ter aparecido

`[F]` **O polo do barramento está a 6599 Hz, 6.1× acima do par LC.**

É separação suficiente para ter chamado rígido ao barramento — a premissa não estava errada — mas
**não são as ordens de grandeza que a expressão sugere**, e é precisamente por isso que o
amortecimento não bateu à primeira. Uma separação de 6× deixa acoplamento suficiente para mover
`ζ` em 70%.

`[I]` **A lição de método é a mesma que atravessa este projeto.** Duas descrições do mesmo circuito,
cada uma correta dentro das suas premissas, e nada que as cruzasse. O resultado só apareceu porque
se cruzaram, e a dívida estava documentada desde 6 de agosto sem que ninguém a fosse pagar.

---

# PARTE N — O que fica em aberto

## N.1 Fechado

| Item | Como |
|---|---|
| Modelo da planta | derivado e verificado |
| `R_L` | orçamento completo, 23.1 mΩ |
| Polo do sensor | incluído, custa 1 a 4° |
| Margens em todo o envelope | 67 a 87° de fase, ganho nunca volta a 0 dB |
| **Reconciliação com a planta do HITL** | **20 ago: 1082 contra 1069 Hz, ζ 0.1866 contra 0.1881** |
| **Premissa de barramento rígido** | **verificada: polo a 6599 Hz, 6.1× o par LC** |
| Papel do notch | seguro, não necessidade |
| Papel do damper | impedância de fonte, não estabilidade |
| Ganho fixo | adequado, justificado |
| Anti-windup | capping, não bumpless |
| Assentamento | quantificado contra o período do P&O |
| **`KI_CC`** | **9.66399**, crossover de CC a 500 Hz, uma década acima do limiar |
| Discretização do notch | Tustin com pré-distorção, nulo verificado a 1040 Hz |
| **Margem do `d_min`** | **zero**, e a fronteira caracterizada em toda a gama |
| Limiar de estagnação do `KI_CC` | reproduzido entre 0.1 e 0.3 |
| Implementação | camada de controlo escrita e verificada contra este modelo |

## N.2 Aberto, e como se fecha

**Confirmar o `KI_CC` na placa.** O valor está dimensionado, a convenção verificada por
reprodução, e o limiar de estagnação reproduzido por simulação de arranque a frio. **O que resta é
o ruído analógico real**, que só a placa dá. O teste (e) do HITL confirma a lógica, não o ruído.

**Medir o `η` de tracking.** É o entregável central da coluna e só o HITL o mede.

**A questao do sombreamento. Fechada a 29 de agosto de 2026.** O teste (c) correu nos seis
cenarios: o P&O simples **nao** chega, e a procura global compensa. Captura de 33.4% para 100% em
sombra funda sob 3x28, perda de seguimento nula nos seis.

`[F]` **E o resultado liga as duas decisoes que estavam separadas neste guia.** O alinhamento dos
grupos cria o pico, e sem varrimento o seguidor nao vai la: 124 W passam de "inalcancavel" a
"alcancavel" e ficam por colher. O varrimento sozinho, sob 2x42, procura numa gama onde o pico
global esta a 23.8 V, abaixo do `V_bus/D_MAX` de 26.67 V e portanto fora do que um buck opera.
**Nenhuma das duas vale nada sem a outra.**

**O layout das células ao longo da corda.** Fixa a incerteza da curvatura, que é hoje a maior
incerteza de modelo do estudo. É uma pergunta a quem constrói a asa, não uma simulação.

**Ruído analógico na placa real.** É a única incógnita que resta nas margens: o modelo assume
sensores ideais.

---

# PARTE O — Constantes

| Símbolo | Valor | Significado |
|---|---|---|
| `L` | 47 µH | indutância principal |
| `Cin` | 128 µF | banco de entrada efetivo |
| `R_L` | **23.1 mΩ** | resistência série de todo o ramo do indutor |
| `V_bus` | 24 V | tensão da bateria |
| `f_sw` | 100 kHz | comutação |
| `T_d` | 100 µs | período de controlo e atraso de transporte |
| `T_a` | 10 ms | período do P&O |
| `ΔV` | 0.25 V | passo do P&O |
| `KI` | **6.54422** | ganho do integrador CV, crossover 100 Hz no MPP |
| `KI_CC` | **9.66399** | ganho do integrador CC, crossover 500 Hz |
| `d_max` | 0.90 | refrescar o condensador de bootstrap |
| `d_min` | `V_bus/V_pv` | calculado a cada ciclo; **margem zero**, ver K.8 |
| margem de anti-windup | 0.1 | insensível entre 0.0 e 0.5 |
| notch | 1040 Hz, ζz = 0.010, ζp = 0.20 | |
| polo do sensor | 1672 Hz | divisor de 9.52 kΩ com 10 nF |
| limite de corrente | 14 A | malha CC |
| trip | 22 A | hardware, < 1 µs |

---

## Se só memorizares seis coisas

1. **Duas equações diferenciais descrevem tudo:** o balanço de carga no condensador de entrada e a
   lei do indutor. Estados `V_pv` e `i_L`, entrada `d`.
2. **A ressonância move-se com o duty** (`fn = d0/(2π√(L·Cin))`, 848 a 1901 Hz), e o ganho DC
   varia como `1/d0²`. É o que torna o problema interessante.
3. **O `R_L` é todo o ramo, não só o DCR do indutor.** Perto de Isc é o único amortecimento que
   existe, e subestimá-lo por um fator de dois foi um erro real do projeto.
4. **Não é LQR porque o problema não é regulação, é arbitragem.** Dois objetivos que competem,
   resolvidos por seletor de mínimo, que nenhuma matriz de ganho exprime.
5. **O anti-windup tem de ser capping, não reconstrução bumpless.** A reconstrução parece mais
   elegante e faz o arranque a frio estagnar. E o `KI_CC` é o outro parâmetro que decide o mesmo
   arranque: 9.66399, uma década acima do limiar, porque um valor pequeno e prudente é o modo de
   falha e não a escolha segura.
6. **A margem do limite inferior de duty tem de ser zero.** Um limite em `V_bus/V_pv + margem`
   comanda uma corrente de `margem·V_pv/R_L`, e um ponto percentual de duty são vinte amperes.
   Com 0.01 o arranque falhava sempre, a qualquer `KI_CC`, e produzia a corrente inversa que o
   limite existia para impedir.
