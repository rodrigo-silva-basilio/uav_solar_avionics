# As constantes de firmware, verificadas uma a uma

**Versão:** 1, 7 de agosto de 2026.
**Estado:** varrimento completo. Seis constantes verificadas, **uma alteração recomendada**.

---

## Porque este documento existe

Duas constantes entraram no `params.h` como *"ponto de partida, a afinar no HITL"* e não eram
inócuas:

- **`D_MIN_MARGIN = 0.01`** comandava mais corrente do que a malha CC tinha autorização para
  permitir, e fazia o arranque a frio falhar em todas as condições testadas.
- **Os limiares térmicos** acabaram por estar certos, mas verificá-los revelou um **modo de falha
  do sensor** que não estava tratado.

**Ambos foram encontrados por acaso** — um ao simular o arranque a frio, outro ao ir buscar
datasheets. Este documento verifica as restantes de propósito.

Cada constante leva o mesmo tratamento: **que restrição física a limita, quanto vale essa restrição
em todo o envelope, e que folga o valor escolhido deixa.**

---

## O resumo

| Constante | Valor | Veredito |
|---|---|---|
| `D_MAX` | 0.90 | **`[F]` correto**, mas pela razão errada |
| `V_REF_MAX` | 62 V | `[F]` inofensivo, verificado |
| `V_REF_MIN` | 30 V | **`[F]` correto** |
| `V_PV_ABSENT` | 30 V | **`[F]` correto, com muita folga** |
| `I_PV_ABSENT` | 0.1 A | `[I]` **margem única**, protegido pela outra condição |
| `DEAD_TIME` | 100 ns | `[I]` plausível, fecha na bancada |
| `FAULT_COOLDOWN` | 100 ms | **`[!]` uma só chamada do supervisor** |

---

# 1. `D_MAX = 0.90` — correto, pela razão errada

## A justificação que estava escrita

*"Limite superior de duty, para refrescar o condensador de bootstrap."*

## O que o bootstrap permite de facto

Com `C6 = 100 nF` e o díodo interno a 0.55 Ω, `τ = 55 ns`. O tempo de low-side, menos os dois
dead-times:

| `D` | Low-side | Menos dead-time | Carga do bootstrap |
|---|---|---|---|
| 0.80 | 2000 ns | 1800 ns | 100% |
| **0.90** | **1000 ns** | **800 ns** | **100%** |
| 0.95 | 500 ns | 300 ns | 99.6% |
| 0.97 | 300 ns | 100 ns | 83.8% |
| 0.98 | 200 ns | 0 ns | 0% |

`[F]` **O bootstrap carrega a 100% até `D = 0.95`.** Não é ele que limita os 0.90.

E há margem de sobra mesmo se falhasse: a queda por ciclo é `Qg/C = 0.58 V`, e há 4.0 V até ao
UVLO do driver, ou seja **sete ciclos consecutivos sem recarga**.

## O que limita de verdade

**Restrição real: o duty que a missão exige.**

| `V_pv` | `V_bus` | `d` para 14 A |
|---|---|---|
| 30 V | 25.2 V | **0.8508** |
| 35 V | 25.2 V | 0.7292 |
| 40 V | 25.2 V | 0.6381 |

**Pior caso 0.8508, contra `D_MAX` de 0.90: folga de 0.049.** É a restrição que morde.

E há uma terceira, que fecha um risco: o clamp inferior só bate no `D_MAX` abaixo de
`V_bus/D_MAX = 28.0 V` com a bateria cheia. **O `V_REF_MIN` é 30 V**, portanto a malha nunca é
levada lá — o que confirma que o colapso descrito na análise do arranque a frio não pode acontecer
com margem zero.

`[F]` **O valor está certo. A justificação no guia estava errada.** Corrigir para a folga de duty a
baixa tensão, não para o bootstrap.

---

# 2. `V_REF_MAX = 62 V` — inofensivo, e vale a pena perceber porquê

## O que preocupava

O limite foi escolhido para ficar abaixo do `Voc` a −20 °C, que é 64.3 V. Mas o `Voc` **desce com a
irradiância**:

| Condição | `Voc` | Folga para 62 V |
|---|---|---|
| −20 °C, 1000 W/m² | 64.3 V | +2.3 V |
| −20 °C, 200 W/m² | 59.0 V | **−3.0 V** |
| −20 °C, 100 W/m² | 56.7 V | **−5.3 V** |
| 0 °C, 100 W/m² | 53.7 V | **−8.3 V** |

**Em quase todas as condições reais, o limite superior está acima do circuito aberto.** A
referência pode ser pedida numa tensão que o painel não consegue sustentar.

## Porque não é problema

Simulado, o P&O a arrancar em 62 V:

| Condição | `Voc` | `V_mpp` | Assenta em | Captura |
|---|---|---|---|---|
| −20 °C, 1000 W/m² | 64.3 V | 54.8 V | 55.0 V | **100%** |
| −20 °C, 200 W/m² | 59.0 V | 49.9 V | 50.0 V | **100%** |
| −20 °C, 50 W/m² | 54.5 V | 45.6 V | 45.5 V | **100%** |
| 25 °C, 1000 W/m² | 57.5 V | 48.4 V | 48.5 V | **100%** |

`[F]` **Converge a 100% em todos os casos.** Uma referência acima do `Voc` significa apenas que a
malha CV puxa o duty ao mínimo e o painel fica em circuito aberto; o P&O vê potência zero, inverte,
e desce para a gama útil.

O `V_mpp` mais alto que alguma vez ocorre é 54.8 V, portanto **o limite tem 7.2 V de folga sobre
qualquer ponto de operação real.**

---

# 3. `V_REF_MIN = 30 V` — correto

O `V_mpp` mais baixo, no caso mais quente:

| Irradiância a 60 °C | `V_mpp` |
|---|---|
| 100 W/m² | 36.5 V |
| 50 W/m² | 34.4 V |
| 20 W/m² | 31.6 V |
| 10 W/m² | 29.5 V |

`[F]` **O limite só morde abaixo de ~20 W/m², onde o array dá 3.6 W.** Não é constrangimento em
nenhuma condição que interesse.

---

# 4. `V_PV_ABSENT = 30 V` — correto, com muita folga

O `Voc` só cai abaixo de 30 V a **0.23 W/m²**, ou seja escuridão efetiva.

| Irradiância | `Voc` | Parece noite? |
|---|---|---|
| 1 W/m² | 34.8 V | não |
| 0.3 W/m² | 30.9 V | não |
| 0.1 W/m² | 27.3 V | **sim** |
| noite, VIN pelo díodo de corpo | 23.0 V | **sim** |

`[F]` **O amanhecer nunca é confundido com noite**, e a condição só é satisfeita quando o painel
está mesmo às escuras.

---

# 5. `I_PV_ABSENT = 0.1 A` — margem única, e é o mais fraco do conjunto

| Irradiância | Corrente no MPP | Margem sobre o limiar |
|---|---|---|
| 50 W/m² | 0.289 A | 2.9× |
| 30 W/m² | 0.173 A | 1.7× |
| **20 W/m²** | **0.115 A** | **1.1×** |
| 17 W/m² | 0.098 A | **1.0×** |

`[I]` **A 17 W/m² a corrente do MPP iguala o limiar.** É a única constante do conjunto sem folga
confortável.

**Mas as duas condições têm de valer ao mesmo tempo**, e a 17 W/m² o `Voc` é 44 V, muito acima dos
30 V. **A deteção está protegida pela tensão, não pela corrente.**

Confiança média. **Não altero**, porque a condição conjunta funciona e mexer numa constante que não
está a falhar acrescenta risco. **Fica registado que a margem de corrente é única**, e que a
proteção efetiva vem do outro critério — o que significa que se algum dia o critério de tensão for
relaxado, este tem de ser reavaliado.

---

# 6. `DEAD_TIME = 100 ns` — plausível, fecha na bancada

Estimativa do tempo de comutação, com `R_g = 4.7 Ω` e carga de plateau de ~21 nC:

```
  corrente de descarga no plateau = 4.5 / 4.7 = 0.96 A
  tempo de comutação              = 21 nC / 0.96 A = 22 ns
  mais atraso do driver           = 20 a 30 ns
```

`[I]` **Os 100 ns cobrem isto com folga de 3 a 4 vezes.**

**O custo:** o díodo de corpo conduz `2 × 100 ns` por ciclo, ou seja **2.0% do período**. A 14 A com
`Vf` de 0.9 V, são **0.25 W**, contra um orçamento térmico de ~5.0 W.

Confiança média. **Não se fecha sem osciloscópio nos pontos de prova 6 e 7**, que é o que o guia de
bancada já prevê. Afinar por cálculo é como afinar snubbers por cálculo: dá um valor plausível e
errado.

---

# 7. `FAULT_COOLDOWN_S = 0.1` — o problema real deste varrimento

`[!]` **O cooldown de 100 ms é exatamente uma chamada do supervisor.**

O supervisor corre a 10 Hz, portanto a sua resolução temporal é de 100 ms. Um cooldown de 100 ms
arredonda para **um único tique**.

Consequências:

- **O intervalo real fica entre 100 e 200 ms**, conforme a fase relativa entre a falha e o tique
  seguinte. Variação de 2× num parâmetro de proteção.
- **O tempo total até latch são 0.5 s** com cinco tentativas. Se o hardware estiver avariado, a
  placa faz cinco tentativas em meio segundo e desiste.

`[I]` **Meio segundo é curto para distinguir uma avaria de um transitório.** Um bordo de nuvem que
provoque um trip legítimo, seguido de outro no religar, consome duas das cinco tentativas em 200 ms.

**Recomendação: subir o cooldown para 0.5 s.** Passa a ser cinco tiques do supervisor, portanto a
resolução deixa de dominar, e o tempo até latch passa a 2.5 s — que é uma janela em que se
distingue uma condição persistente de um transitório.

```c
/** Wait before rearming after a trip. Five supervisor ticks: at 100 ms it
 *  was a single tick, so the real interval landed anywhere between 100 and
 *  200 ms depending on phase, and the full retry budget was spent in half a
 *  second. That is too short to tell a genuine hardware fault from a cloud
 *  edge that tripped the converter twice in a row. */
#define FAULT_COOLDOWN_S        0.5f
```

`[I]` Confiança média. **É política, não física** — não há valor certo, há valores defensáveis. O
argumento a favor de 0.5 s é que a resolução do supervisor deixa de dominar; o argumento contra é
que atrasa a recuperação de um trip legítimo em 0.4 s. Contra um voo de oito horas, isso não pesa.

---

## O que muda

| Ficheiro | Alteração |
|---|---|
| `params.h` | `FAULT_COOLDOWN_S` de `0.1f` para `0.5f` |
| `guia_placa_v3.md` | justificação do `D_MAX`: folga de duty, não bootstrap |
| `guia_firmware_v3.md` | as sete constantes passam a ter proveniência registada |

## E o que este varrimento ensina

**Das sete constantes, cinco estavam certas, uma estava certa pela razão errada, e uma tem um
problema de resolução.**

`[I]` A taxa de acerto de valores escolhidos por instinto é boa mas não é um. O que distingue os
que falharam — `D_MIN_MARGIN`, e agora o cooldown — é que **ambos são grandezas cujo efeito não é
proporcional ao valor**: a margem convertia-se em corrente por um fator de 2000, e o cooldown
convertia-se em tiques por um fator de 10.

**A regra que sai daqui: antes de aceitar uma constante, converte-a para a grandeza que ela
realmente controla.** Um ponto percentual de duty são vinte amperes; cem milissegundos são um
tique.
