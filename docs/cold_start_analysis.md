# O arranque a frio, o `KI_CC`, e um bug no limite inferior de duty

**Versão:** 1, 7 de agosto de 2026.
**Estado:** análise fechada. **Uma constante do firmware tem de mudar antes de setembro.**

Este documento fecha uma incerteza que estava marcada `[I]` no guia de controlo, e ao fazê-lo
encontrou um defeito de projeto que teria feito o arranque a frio falhar **em todas as condições
testadas**.

Escrito para se ler sem contexto prévio.

---

## Índice

| Parte | Assunto |
|---|---|
| **A** | O que estava por fechar, e porquê |
| **B** | O que é o arranque a frio, e porque é delicado |
| **C** | O que é o limite inferior de duty |
| **D** | **A descoberta: o limite fecha-se sobre si mesmo** |
| **E** | Onde está a fronteira, e porque depende da irradiância |
| **F** | Porque uma margem fixa não pode funcionar |
| **G** | A correção, e a verificação com ruído |
| **H** | O `KI_CC`, agora fechado |
| **I** | O que muda no código e nos guias |

---

# PARTE A — O que estava por fechar

O guia de controlo, Parte K.4, regista:

> O **`KI_CC` é o parâmetro crítico do arranque a frio.** Abaixo de um limiar (entre 0.3 e 1.0 no
> modelo), o arranque estagna **independentemente da política de anti-windup**.

Esse número governa uma constante do firmware. **E o script que o produziu não existe no
repositório** — o `buck_plant.py` é a planta, não o controlador. O valor estava a ser carregado por
confiança.

O `KI_CC` do firmware foi dimensionado em 9.66399, alegadamente uma década acima do limiar. Mas
"uma década acima" só significa alguma coisa se as unidades forem as mesmas, e isso não estava
verificado contra a experiência original.

**Este documento reproduz a experiência.** Fecha a malha que o firmware implementa, nas mesmas
unidades do modelo em frequência, e varre o ganho até o arranque falhar.

---

# PARTE B — O arranque a frio

## B.1 O que é

O conversor liga com o painel ao sol e a bateria carregada, mas **sem estar a puxar corrente
nenhuma**. Portanto o painel está no seu circuito aberto, uns 57.5 V, e a corrente no indutor é
zero.

O objetivo é chegar ao ponto de máxima potência, que a 1000 W/m² está a 48.4 V com 11.8 A a
entrar na bateria.

## B.2 Porque é delicado

**Os integradores arrancam a zero**, portanto o duty também. E um duty de zero não é neutro: com o
MOSFET de cima sempre desligado, a bateria vê o painel através do indutor sem nada a segurar.

O sistema tem de subir o duty até `V_bus/V_pv`, que é onde a corrente é exatamente zero, e depois
um bocadinho mais, que é onde começa a fluir corrente para a bateria.

**A distância entre "não flui nada" e "flui a corrente nominal" é minúscula.** No MPP a 1000 W/m²:

```
  duty com corrente zero  = 24 / 48.42       = 0.4957
  duty com 11.8 A         = (24 + 0.27)/48.42 = 0.5012
                                                ──────
                            diferença            0.0055
```

**Meio ponto percentual de duty separa o repouso do funcionamento nominal.** E a baixa irradiância
é pior: a 100 W/m², a diferença é de **0.00056**, ou seja meio milésimo.

`[F]` É esta estreiteza que torna tudo o resto deste documento importante.

---

# PARTE C — O limite inferior de duty

## C.1 Porque existe

Se `d < V_bus/V_pv`, a corrente do indutor **inverte**: a bateria começa a injetar no painel.

E há um problema de instrumentação: os amplificadores de shunt têm a referência à massa, portanto
**só medem corrente positiva**. Com a corrente invertida, o sensor lê zero e o firmware fica cego.

Pior, se o duty descesse muito, a corrente inversa seria enorme: a `d = 0`, seria
`−24 / 0.0231 = −1039 A`.

**Daí o limite:**

```c
d_min = V_bus / V_pv + margem;
d = clamp(d, d_min, D_MAX);
```

A margem era **0.01**.

## C.2 A conta que levantou a suspeita

Em regime permanente, `i_L = (d·V_pv − V_bus) / R_L`. Portanto um limite em
`V_bus/V_pv + margem` **comanda uma corrente** de `margem · V_pv / R_L`.

Com a margem a 0.01:

| `V_pv` | `d_min` | Corrente comandada | `d` para 14 A | |
|---|---|---|---|---|
| 35.0 V | 0.6957 | **15.2 A** | 0.6950 | acima do limite |
| 48.0 V | 0.5100 | **20.8 A** | 0.5067 | acima do limite |
| 58.0 V | 0.4238 | **25.1 A** | 0.4194 | **acima do trip** |
| 64.0 V | 0.3850 | **27.7 A** | 0.3801 | **acima do trip** |

`[F]` **Em todos os pontos do envelope, o limite inferior comanda mais corrente do que a malha CC
tem autorização para permitir.** E acima de ~55 V comanda mais do que o trip por hardware, que
corta aos 22 A.

O limite é aplicado **depois** do seletor de mínimo, portanto sobrepõe-se à malha de corrente. A
malha CC fica sem autoridade.

---

# PARTE D — A descoberta: o limite fecha-se sobre si mesmo

A conta estática já era má. A simulação mostrou que o efeito real é pior, porque **há
realimentação positiva**.

## D.1 O traçado

Arranque a frio a 1000 W/m², com a margem a 0.01:

| Tempo | `V_pv` | `d_min` | duty | `i_L` | Quem manda |
|---|---|---|---|---|---|
| 0.0 ms | 57.33 V | 0.4277 | 0.4277 | 1.15 A | **`d_min`** |
| 5.0 ms | 32.43 V | 0.7399 | 0.7399 | 9.09 A | **`d_min`** |
| 10.0 ms | 26.78 V | 0.9000 | 0.9000 | 7.01 A | **`d_min`** |
| 20 ms | 26.85 V | 0.9000 | 0.9000 | 6.95 A | **`d_min`** |
| 250 ms | 26.85 V | 0.9000 | 0.9000 | 6.95 A | **`d_min`** |

`[F]` **O `d_min` manda desde o primeiro ciclo até ao fim. A malha CV nunca chega a ter controlo.**

## D.2 O mecanismo

```
      duty sobe
          │
          ▼
   mais corrente puxada do painel
          │
          ▼
      V_pv desce
          │
          ▼
   V_bus/V_pv sobe  ──►  d_min sobe  ──►  volta ao topo
```

**O `d_min` é função de `V_pv`, e subir o duty faz descer o `V_pv`.** É um laço de realimentação
positiva, e quando o ganho passa de um, corre até bater no `D_MAX`.

O sistema fica preso a 0.90 de duty, com o painel a 26.85 V — bem à esquerda do MPP, na zona de
corrente quase constante. **Captura: 58.7% da potência disponível.**

## D.3 E não é o `KI_CC` que decide

Varrendo o ganho da malha de corrente sobre cinco ordens de grandeza, com a margem a 0.01:

| `KI_CC` | `V_pv` final | Captura |
|---|---|---|
| 0.01 | 26.64 V | 58.7% |
| 0.3 | 26.64 V | 58.7% |
| 9.66 | 26.64 V | 58.7% |
| 100 | 26.64 V | 58.7% |

`[F]` **Idêntico em todos.** Com a margem a 0.01, o `KI_CC` é irrelevante — o arranque falha
sempre, e o valor bem dimensionado do firmware não teria salvo nada.

## D.4 E a margem provoca exatamente aquilo que existe para impedir

O limite inferior existe para impedir corrente inversa. **Com a margem a 0.01, produz-a.**

Quando o `V_pv` colapsa o suficiente, o `d_min` ultrapassa o `D_MAX` e o clamp satura:

```c
d = min(max(d, d_min), D_MAX);      /* d_min > D_MAX  ->  d = D_MAX */
```

A partir daí o duty fica preso em 0.90, e a corrente em regime é `(0.90·V_pv − V_bus)/R_L`, que
**inverte abaixo de `V_bus/0.90 = 26.67 V`**:

| `V_pv` | `d_min` pedido | duty aplicado | `i_L` em regime |
|---|---|---|---|
| 30.0 V | 0.8100 | 0.8100 | +13.0 A |
| 26.7 V | 0.9099 | 0.9000 | +0.1 A |
| 25.0 V | 0.9700 | 0.9000 | **−64.9 A** |
| 22.0 V | 1.1009 | 0.9000 | **−181.8 A** |
| 20.0 V | 1.2100 | 0.9000 | **−259.7 A** |

`[F]` **A margem leva o sistema para o único regime em que o limite deixa de proteger.** Com margem
zero, o `d_min = V_bus/V_pv` só passaria o `D_MAX` abaixo de 26.67 V, e não há colapso que lá leve —
porque não há colapso.

Verificado dinamicamente na Parte G.4: numa queda brusca de irradiância, a margem a 0.01 produz
**−4.7 A** de corrente inversa real, invisível aos sensores.

---

# PARTE E — Onde está a fronteira

## E.1 A condição

O limite só é sustentável se a corrente que comanda for menor do que a que o painel consegue
entregar:

```
   margem · V_pv / R_L   <   i_L no MPP
```

Reordenando:

```
   margem  <  R_L · i_L,MPP / V_pv,MPP
```

**E o lado direito depende da irradiância**, porque a corrente disponível depende dela.

| Irradiância | `P_mpp` | `V_mpp` | `i_L,MPP` | Margem máxima |
|---|---|---|---|---|
| 1000 W/m² | 283.9 W | 48.42 V | 11.83 A | **0.00564** |
| 700 | 194.0 W | 47.32 V | 8.08 A | 0.00394 |
| 400 | 106.5 W | 45.61 V | 4.44 A | 0.00225 |
| 200 | 50.6 W | 43.48 V | 2.11 A | 0.00112 |
| 100 | 24.0 W | 41.36 V | 1.00 A | **0.00056** |
| 50 | 11.3 W | 39.25 V | 0.47 A | 0.00028 |

## E.2 A verificação por simulação

Captura no arranque a frio, contra margem e irradiância:

| Margem | 1000 | 700 | 400 | 200 | 100 W/m² |
|---|---|---|---|---|---|
| 0.0000 | **100%** | **100%** | **100%** | **100%** | **100%** |
| 0.0010 | 100% | 100% | 100% | 100% | 69.5% |
| 0.0020 | 100% | 100% | 100% | 66.1% | 69.7% |
| 0.0030 | 100% | 100% | 62.8% | 66.2% | 69.3% |
| 0.0050 | 100% | 60.6% | 63.0% | 66.0% | 69.6% |
| 0.0100 | 62.6% | 59.9% | 63.7% | 67.0% | 70.1% |

`[F]` **A fronteira medida bate com a fórmula em todas as colunas.** A 400 W/m² a fórmula dá
0.00225 e a simulação falha a 0.003; a 100 dá 0.00056 e falha a 0.001.

---

# PARTE F — Porque uma margem fixa não pode funcionar

A margem tem de ser **maior que o ruído**, senão o limite move-se sozinho, e **menor que o valor da
Parte E**, senão colapsa.

## F.1 O ruído de quantização

O ADC tem 12 bits sobre 3.3 V, portanto 0.806 mV por bit. Passando pelos divisores:

```
  V_pv  : 0.806 mV / 0.0476 = 16.9 mV por bit
  V_bus : 0.806 mV / 0.0833 =  9.7 mV por bit
```

E o erro que isso induz no `d_min = V_bus/V_pv`:

| `V_pv` | Erro em `d_min` por bit | Corrente equivalente |
|---|---|---|
| 35 V | 0.000608 | 0.92 A |
| 48 V | 0.000378 | 0.79 A |
| 58 V | 0.000288 | 0.72 A |
| 64 V | 0.000250 | 0.69 A |

## F.2 O conflito

```
  margem máxima a 100 W/m²  =  0.00056
  um bit de quantização     =  0.00038
                               ────────
  a margem cabe em           1.5 bits
```

`[F]` **A margem admissível é uma vez e meia o passo de quantização.** Não há folga para ruído de
comutação, offset, nem deriva térmica — e isso antes de contar com qualquer ruído real da placa.

**Uma margem fixa não resolve.** O intervalo entre "grande que chegue para o ruído" e "pequena que
chegue para não colapsar" está vazio a baixa irradiância.

---

# PARTE G — A correção

## G.1 Margem zero

```c
#define D_MIN_MARGIN            0.0f
```

O limite passa a ser exatamente `V_bus / V_pv`, que é o ponto onde a corrente é zero.

**Não é um compromisso, é o valor certo**, e a razão é que o limite não tem de comandar corrente
nenhuma — tem só de impedir que o duty caia abaixo do ponto de corrente nula. Quem comanda a
corrente é a malha CV.

## G.2 Verificação com ruído de quantização

Arranque a frio com o `d_min` calculado a partir de valores quantizados, como no firmware real:

| Irradiância | Captura | `i_L` final | `i_L` mínima em regime | Corrente inversa? |
|---|---|---|---|---|
| 1000 W/m² | **100.0%** | 11.70 A | 0.00 A | não |
| 400 | **100.0%** | 4.41 A | 0.00 A | não |
| 100 | **100.0%** | 1.00 A | 0.00 A | não |

`[F]` **Nenhuma corrente inversa, em nenhuma condição.**

A razão é que **em funcionamento normal o limite nunca está ativo.** No MPP a duty é 0.5012 e o
limite está em 0.4957 — o duty está por cima. O limite só morde durante o transitório de arranque e
quando o painel não consegue entregar o que lhe é pedido, que é exatamente quando deve morder.

E se o ruído fizer o duty cair um bit abaixo, a corrente inverte-se ligeiramente, o que carrega o
condensador de entrada, o que faz subir o `V_pv`, o que faz **descer** o `d_min`. **Realimentação
negativa.** Auto-limitante.

## G.3 E o limite continua a fazer trabalho útil

Sem limite nenhum, o arranque a frio com `KI_CC = 9.66` tem um pico de corrente de **59.2 A** —
quase três vezes o trip por hardware. Com o limite a margem zero, o pico é de **12.5 A**.

`[I]` A razão é que o limite dá ao arranque um duty inicial sensato, em vez de o obrigar a subir
de zero enquanto os integradores acumulam. **Confiança alta.** O limite não é dispensável; é a
margem que estava errada.

## G.4 Os ensaios de esforço, que é onde se procurou o contra-exemplo

Confirmar que uma correção funciona não chega. Estes ensaios foram desenhados para a **fazer
falhar**.

### Ruído acima da quantização

Ruído gaussiano nos dois canais de tensão, muito além do passo do ADC:

| Ruído (RMS) | Margem | Captura | `i_L` mínima | Corrente inversa? |
|---|---|---|---|---|
| 0 LSB | 0.0000 | 100.0% | 11.70 A | não |
| 3 LSB | 0.0000 | 100.0% | 11.65 A | não |
| 10 LSB | 0.0000 | 100.0% | 11.23 A | não |
| **30 LSB** | **0.0000** | **99.9%** | **7.76 A** | **não** |

`[F]` **Nem com 30 LSB de ruído, que é oito vezes o que a quantização impõe, aparece corrente
inversa.** A razão está em G.2: em regime o duty de operação está acima do limite, portanto o
limite não está ativo e o ruído nele não chega à saída.

### Queda brusca de irradiância

De 1000 para 100 W/m² instantaneamente, que é o caso em que o painel deixa de conseguir entregar o
que o limite pede:

| Margem | Captura final | `i_L` mínima | `i_L` máxima |
|---|---|---|---|
| **0.0000** | **100.0%** | **+0.46 A** | 11.70 A |
| 0.0010 | 69.6% | +0.67 A | 11.70 A |
| 0.0020 | 69.6% | +0.60 A | 11.70 A |
| 0.0050 | 69.6% | +0.41 A | 11.70 A |
| 0.0100 | 69.6% | **−4.70 A** | 6.95 A |

`[F]` **Este é o ensaio decisivo.** Com margem zero o sistema recupera para 100%. Com qualquer
margem positiva estagna. E com 0.01 produz corrente inversa real, que é exatamente o que o limite
existia para impedir.

### Robustez às tolerâncias

| Eixo | Gama testada | Margem zero | Margem 0.01 |
|---|---|---|---|
| `R_L` | 21.6 a 26.0 mΩ | 100% | 69.9 a 70.7% |
| `V_bus` | 20.0 a 25.2 V | 100% | 49.7 a 62.4% |
| Irradiância | 50 a 1000 W/m² | 100% | 58.7 a 70.1% |

`[F]` **A conclusão não depende de nenhuma tolerância.** E a margem a 0.01 é pior com a bateria
descarregada, onde a captura cai a 49.7%.

---

# PARTE H — O `KI_CC`, agora fechado

Com a margem corrigida, a experiência original reproduz-se.

| `KI_CC` | 1000 W/m² | 400 | 200 | 100 |
|---|---|---|---|---|
| 0.01 | 0.0% | 0.0% | 0.0% | 0.0% |
| 0.03 | 0.0% | — | — | — |
| 0.1 | 95.1% | 100% | 99.9% | 98.2% |
| **0.3** | **100%** | **100%** | **100%** | **100%** |
| 1.0 | 100% | 100% | 100% | 100% |
| **9.66399** | **100%** | **100%** | **100%** | **100%** |
| 100 | 100% | 100% | 100% | 100% |

`[F]` **O limiar está entre 0.1 e 0.3, o que confirma o "entre 0.3 e 1.0" do guia de controlo**, e
confirma-o pelo lado conservador.

**O `KI_CC = 9.66399` fica uma década e meia acima do limiar**, com captura de 100% em toda a gama
de irradiância testada, e com pico de corrente de 12.5 A contra um trip de 22 A.

`[F]` **A marcação passa de `[I]` a `[F]`.** A convenção de unidades está confirmada por reprodução
da experiência, não por inferência de convenção.

## H.1 E fica explicado porque é que a experiência original não viu o problema do `d_min`

O limiar de 0.3 a 1.0 só é observável **com o limite inferior desativado ou com a margem a zero**.
Com a margem a 0.01, o arranque falha a todos os ganhos.

`[I]` **A conclusão é que a simulação original não tinha o limite inferior de duty.** É consistente
com o `buck_plant.py` existente, que também não o tem. Confiança alta.

Isso não invalida o resultado original — invalida a suposição de que ele continuava a aplicar-se
depois de o limite ter sido acrescentado.

---

# PARTE I — O que muda

## I.1 No firmware

```c
/* firmware/include/params.h */

/** Headroom above V_bus/V_pv. Zero, and that is the correct value rather
 *  than a compromise: the limit exists to stop the duty falling below the
 *  point of zero inductor current, not to command any current of its own.
 *
 *  A margin of m commands a steady-state current of m*V_pv/R_L, so the old
 *  value of 0.01 asked for 20.8 A at the nominal operating point and 27.7 A
 *  near open circuit, past both the 14 A loop limit and the 22 A hardware
 *  trip. Worse, d_min depends on V_pv and raising duty lowers V_pv, so the
 *  limit fed itself: cold start ran away to D_MAX and settled at 59 per cent
 *  of available power, at every irradiance and every value of KI_CC.
 *
 *  A fixed non-zero margin cannot work. It must exceed measurement noise and
 *  stay below R_L*i_L,MPP/V_pv, and at 100 W/m2 that upper bound is 1.5 ADC
 *  counts. The interval is empty.
 *
 *  See docs/cold_start_analysis.md and tools/cold_start.py.
 */
#define D_MIN_MARGIN            0.0f
```

**O `KI_CC` não muda.** 9.66399 está confirmado.

## I.2 No `guia_controlo_v4.md`

A Parte K.4 diz que o `KI_CC` é *"o parâmetro crítico do arranque a frio"*. **Continua verdade, com
uma condição:** só quando o limite inferior não está a mandar. Acrescentar:

> **Nota da v4:** este limiar foi reproduzido em agosto de 2026 e confirma-se — entre 0.1 e 0.3 —
> **mas só com o limite inferior de duty à margem zero.** Com a margem que o firmware tinha
> inicialmente (0.01), o arranque falha a qualquer `KI_CC`, porque o limite comanda mais corrente do
> que o painel entrega e realimenta-se positivamente. Ver `cold_start_analysis.md`.

E a Parte K.7, que descreve o comportamento de arranque, precisa de corrigir a margem de 0.01 para
zero.

## I.3 No `guia_firmware_v3.md`

A Parte D.6 e a tabela de constantes da Parte N dizem `D_MIN_MARGIN = 0.01 (a varrer)`. Passa a
zero, e deixa de ser "a varrer" — está varrido.

E o item 4 da lista de riscos, *"margem do `d_min` = 0.01, confiança média, varrer no HITL"*, sai:
está fechado por análise.

## I.4 O que isto ensina, e é transferível

**Um limite de segurança que comanda uma ação não é um limite, é um comando.**

O `d_min` foi acrescentado para impedir uma condição perigosa. Com margem zero faz exatamente isso.
Com margem positiva deixa de impedir e passa a **exigir**, e o que exigia era mais do que o sistema
podia dar.

`[I]` E o erro era invisível a olho: 0.01 parece uma margem pequena e prudente num número que vive
entre 0 e 1. **Só se vê ao converter a margem para a grandeza que ela realmente controla**, que
neste caso é corrente. Um ponto percentual de duty são vinte amperes.

---

# PARTE J — Como esta análise foi verificada

Porque a conclusão muda uma constante de produção, e porque o valor errado veio de um "ponto de
partida" que ninguém verificou.

| # | Verificação | Resultado |
|---|---|---|
| V1 | Modelo de array contra o `pdu_shading.py` | `n` a 2e-5, `I0` a 2.7e-4 |
| V1 | Contra os quatro pontos do datasheet | `Pmp` a 0.001%, `Vmp` a 0.09%, `Voc` e `Isc` exatos |
| V2 | Balanço de potência em regime | fecha a **0.0000%** |
| V2 | Duty contra `(V_bus + R_L·i_L)/V_pv` | concorda a 1e-16 |
| V3 | Convergência do integrador | idêntico de 10 a 100 subpassos |
| V4 | A estagnação é permanente | igual a 0.25 s, 1 s e 5 s |
| V5 | Robustez a `R_L` | conclusão inalterada em toda a banda |
| V6 | Robustez a `V_bus` | conclusão inalterada de 20 a 25.2 V |
| V7 | `Voc` a −20 °C | 64.3 V, **coincide com o guia da placa** |
| V8 | Ruído até 30 LSB | sem corrente inversa |
| V9 | Queda brusca de irradiância | margem zero recupera, positiva não |
| V10 | Mecanismo da corrente inversa | derivado e confirmado |

`[I]` **A V7 é a verificação mais valiosa**, porque o `Voc` a −20 °C de 64.3 V é um número que
existe independentemente no `guia_placa_v3.md`, calculado por outra via. O modelo reproduz-o sem
ter sido ajustado para isso.

---

## Se só memorizares cinco coisas

1. **A margem de 0.01 no limite inferior de duty fazia o arranque a frio falhar em todas as
   condições**, com captura de 59% em vez de 100%.
2. **O mecanismo é realimentação positiva:** o limite depende de `V_pv`, e subir o duty faz descer
   o `V_pv`, o que sobe o limite. Corre até bater no `D_MAX`.
3. **Uma margem fixa não pode funcionar.** Tem de ser maior que o ruído e menor que
   `R_L·i_L,MPP/V_pv`, e a baixa irradiância esse intervalo está vazio.
4. **A correção é margem zero**, e o ensaio decisivo é a queda brusca de irradiância: com margem
   zero o sistema recupera para 100%, com 0.01 estagna e produz −4.7 A de corrente inversa —
   exatamente o que o limite existia para impedir. O limite continua a fazer trabalho útil,
   cortando o pico de arranque de 59 para 12.5 A.
5. **O `KI_CC` = 9.66399 está confirmado.** O limiar de estagnação reproduz-se entre 0.1 e 0.3, e o
   valor do firmware fica uma década e meia acima.
