# As simulações do PDU v1 — guia completo, do zero

**Versão:** 3, 6 de agosto de 2026. Substitui a v2.
**Estado:** o modelo de energia reproduz o baseline; os varrimentos estão fechados. Esta versão
incorpora o termo de curvatura do perfil e a correção do critério de persistência.

Este documento explica **que simulações existem, o que cada uma calcula, como funciona por
dentro, que conclusões produziu, e onde estão os seus limites**. Não assume familiaridade com o
código.

---

## Índice

| Parte | Assunto |
|---|---|
| **A** | Porquê simular, e o que uma simulação pode e não pode dizer |
| **B** | O mapa: cinco famílias de simulação |
| **C** | O modelo de energia: a cadeia completa |
| **D** | O erro do fator de packing, e a lição |
| **E** | O modelo de controlo |
| **F** | O modelo de sombreamento |
| **G** | Os varrimentos de premissas |
| **H** | Os varrimentos de janela e ano |
| **I** | As verificações de hardware |
| **J** | O que tudo isto concluiu |
| **K** | Os limites honestos |

---

# PARTE A — Porquê simular

## A.1 A ideia

Não podes construir dez aviões solares para ver qual voa. Mas podes escrever um programa que
simula o balanço de energia ao longo de dias e perguntar-lhe: "com este painel, esta bateria e
este consumo, o avião sobrevive à noite?"

Isso é um modelo: uma representação matemática que corres no computador para responder a
perguntas sem construir nada.

## A.2 Porque não chega uma conta de guardanapo

Podias fazer "o painel dá X, o avião gasta Y, logo sobra X−Y". O problema é que **X e Y não são
constantes**. O sol move-se, a temperatura muda, as nuvens passam. Uma média engana; um modelo
**integra ao longo do tempo real**, capturando os picos e os vales que decidem se a bateria chega
à manhã.

O teu resultado prova isto duas vezes. A colheita diária média é o dobro do consumo, e mesmo
assim o sistema falha, porque a colheita chega toda de dia e a noite tem 13 horas. E o ano 2018
tem potência sustentável acima da carga — 50 W contra 45 — e mesmo assim deixa 291 Wh por
alimentar, porque a energia chega na altura errada.

## A.3 O que uma simulação não pode dizer

Uma simulação diz-te o que acontece **dado o modelo**. Não te diz se o modelo está certo.

É por isso que os documentos deste projeto separam sistematicamente:

| Etiqueta | Significado |
|---|---|
| `[F]` | verificado contra datasheet, medição ou código |
| `[I]` | inferência, com nível de confiança declarado |
| `[S]` | especulação |

E é por isso que a análise de sensibilidade existe: **não para dar um número melhor, mas para
saber quanto o número depende de coisas que ninguém mediu.**

---

# PARTE B — O mapa

Cinco famílias, com propósitos diferentes.

```
┌─────────────────────────────────────────────────────────────────┐
│ 1. MODELO DE ENERGIA          "a missão fecha?"                 │
│    panel.py, battery.py, simulation.py, pvgis.py                │
│    → colheita, défice, potência sustentável                     │
├─────────────────────────────────────────────────────────────────┤
│ 2. MODELO DE CONTROLO         "a malha é estável?"              │
│    cv_loop_model.py                                             │
│    → margens, crossover, assentamento                           │
├─────────────────────────────────────────────────────────────────┤
│ 3. MODELO DE SOMBREAMENTO     "o P&O prende-se?"                │
│    pdu_shading.py, pdu_camber.py, camber_factor.py              │
│    → captura sob sombra parcial, e o custo da curvatura         │
├─────────────────────────────────────────────────────────────────┤
│ 4. VARRIMENTOS                "de que é que o veredito depende?"│
│    sensitivity.py, window_sweep.py, tilt_sensitivity.py         │
│    → ranking de alavancas, dispersão do veredito                │
├─────────────────────────────────────────────────────────────────┤
│ 5. VERIFICAÇÕES DE HARDWARE   "os componentes aguentam?"        │
│    inductor_envelope.py, cap_check.py, cap_sizing.py,           │
│    current_conditions.py                                        │
│    → envelopes térmicos, dimensionamento                        │
└─────────────────────────────────────────────────────────────────┘
```

---

# PARTE C — O modelo de energia

## C.1 A pergunta

**Este UAV consegue voar dias seguidos com este sistema de energia, neste local e nesta época?**

E, mais fina e mais útil: **que fatores mais pesam nessa resposta?** Porque se souberes qual
domina, sabes onde vale a pena melhorar, e sabes se a tua coluna é onde a batalha se ganha.

## C.2 O local e a época

Pampilhosa da Serra (40.05 N, −7.95 E), a partir do dia 258 do ano, ou seja meados de setembro.
Sete dias.

A escolha é deliberada: **pior caso plausível da janela de vigilância de incêndios.** O risco de
incêndio ainda é alto e a geração já caiu do pico de junho. A irradiância vem do PVGIS, dados
medidos, não de uma fórmula idealizada.

**Esta escolha revelou-se ser a maior alavanca do estudo inteiro.** Ver Parte H.

## C.3 A cadeia, elo a elo

```
irradiância PVGIS → potência do painel → menos perdas → bateria → voo → sobra ou falta
```

### C.3.1 O painel (`panel.py`)

A cadeia de perdas, explícita:

```
P = G × A_células × η_célula × f_temp(G, T_ar) × η_mismatch × η_camber × η_conversão × η_tracking
```

| Fator | Valor | Origem |
|---|---|---|
| `A_células` | 84 × 0.015333 = **1.288 m²** | área validada reproduzindo a eficiência do datasheet nos bins G-J com <0.2 pp de erro |
| `η_célula` | **0.2204** | `Pmp / (área × 1000)`, não um 0.22 redondo |
| `f_temp` | ver abaixo | modelo NOCT |
| `η_mismatch` | 0.97 | tolerância de engenharia, **declarada como não medida** |
| `η_camber` | **0.958** | **calculado**, ver C.3.2 |
| `η_conversão` | 0.97 | buck síncrono, a medir na bancada |
| `η_tracking` | 0.98 | escada da literatura para irradiância uniforme |

**O modelo térmico.** Uma célula solar perde potência quando aquece, uns −0.32%/°C na C60. Ao sol
não está aos 25 °C de referência, está a 40, 50 ou 60 °C. Ignorar isso sobrestima a colheita.

```
T_célula = T_ar + (NOCT − 20) / 800 × G

f_temp = 1 + coef × (T_célula − 25)
```

O `NOCT` é a temperatura que a célula atinge em condições nominais, 45 °C de catálogo. A
convenção fixa a referência a 800 W/m² e 20 °C de ambiente, e daí vem o `(NOCT−20)/800`.

**O `T_ar` é a série horária real do PVGIS** (campo `T2m`), não uma constante.

Resultado: **fator térmico ponderado pela energia de 0.9695**, ou seja a temperatura tira 3.1% da
colheita.

### C.3.2 A curvatura do perfil, e porque é que o fator existe

Este termo foi acrescentado em agosto de 2026 e **tapa um buraco que a correção do fator de
packing tinha aberto** — ver Parte D.

**O mecanismo, do zero.** As células estão coladas à superfície superior da asa, que não é plana.
Um perfil aerodinâmico tem curvatura: perto do bordo de ataque a superfície inclina-se muito, a
meio quase nada, atrás inclina-se ao contrário.

Células em posições diferentes ao longo da corda têm portanto **normais diferentes**, e recebem
irradiância diferente. Estão **em série dentro do mesmo grupo de bypass**, onde a mais fraca
estrangula a corrente de todas. É o mesmo mecanismo do sombreamento, num eixo que o modelo de
sombreamento não tratava.

**O layout, derivado e não lido.** Não existe tabela pública com o arranjo do AtlantikSolar.
Deriva-se das contagens: 88 células C60 de 125 mm em 5.6 m de envergadura só admite **duas
fileiras** (44 × 0.125 = 5.50 m, 98% da envergadura). Três não dá inteiro; quatro deixaria meia
asa vazia. E a corda, do equilíbrio de sustentação, dá 0.24 a 0.34 m, portanto duas fileiras
cobrem 74 a 100% dela.

**O número, e porque não são 90%.** Sob feixe direto puro a penalização é de 10% — que por
coincidência é o fator que a tese do Parada (LEEUAV, IST 2016) aplica sem derivação nenhuma.

Mas **sob luz difusa a penalização desaparece**. A difusa é isotrópica: chega igual às duas
fileiras, portanto não cria desajuste. E a fração difusa é maior precisamente quando o sol está
baixo, que é onde a penalização morderia mais.

| Fração difusa | `η_camber` |
|---|---|
| 0% | 90.0% |
| 25% | 92.7% |
| 50% | 96.4% |
| 100% | 100.0% |

O `camber_factor.py` percorre a janela **hora a hora** contra o split beam/difuso que o PVGIS já
descarrega, e dá **0.958 para 2020**.

**E há uma anticorrelação que importa:**

| Ano | Fração difusa | `η_camber` |
|---|---|---|
| 2016 | 25.6% | 0.9262 |
| 2017 | 28.1% | 0.9312 |
| 2018 | 27.2% | 0.9276 |
| 2019 | 49.7% | 0.9605 |
| 2020 | 55.6% | 0.9584 |

`[F]` **Os anos maus são maus porque têm nuvens, e as nuvens são exatamente o que anula a
penalização geométrica.** Os anos limpos perdem 7.4%, os nublados 4.2%. Consequência: **a
dispersão entre anos encolhe**, e o mecanismo é físico, não coincidência.

`[I]` A banda declarada é **0.90 a 0.96**, mais larga que a do mismatch, porque assenta em duas
incógnitas geométricas reais: o perfil da asa, que move o fator entre 86 e 94% sob feixe puro, e a
fração difusa, que o empurra para cima. Confiança média.

### C.3.3 A escolha de N = 84 células

Não é assunção, é decisão com justificação elétrica:

```
84 = 2 asas × 42 (6 × 7)
Vmp,STC  = 48.5 V    ← coerente com o barramento nominal de 48 V
Voc(−20 °C) = 64.3 V ← 15.7 V de margem para o INA240 (80 V)
                       35.7 V de margem para os MOSFETs (100 V)
```

**Os 64.3 V são a origem de todas as regras de clearance da PCB.** O modelo de energia e o
projeto elétrico partilham este número.

### C.3.4 A bateria (`battery.py`)

**Contagem de Coulomb:** integra a corrente que entra e sai para saber o estado de carga.

```
dSoC/dt = −I_bat / Q
```

A capacidade `Q = 38.4 Ah` usa a capacidade **nominal** da célula (3.2 Ah), não a típica
(3.35 Ah). É uma escolha deliberada: um estudo de viabilidade não deve assentar no melhor caso.

A tensão lê-se de uma tabela OCV(SoC) da NCR18650B. Configuração 6S12P, 72 células, ~829 Wh.

**O piso de 20% de SoC** é o limite de profundidade de descarga do lítio. Quando o SoC lá chega, a
bateria deixa de entregar e a energia de carga não fornecida acumula-se como **défice**.

### C.3.5 O consumo (`params.py`)

45 W constantes, da plataforma de referência ETH AtlantikSolar. **Provisório e declarado como
otimista:** exclui subida (picos de ~450 W) e penalização de vento. É um piso de voo nivelado.

Vem da coluna do João e é a interface entre as duas colunas.

### C.3.6 O integrador (`simulation.py`)

Corre a simulação em passos de 15 minutos ao longo de 7 dias. A cada passo: colheita menos
consumo, a diferença carrega ou descarrega a bateria.

### C.3.7 O que significa "persistente", e porque é que a definição mudou

Esta secção existe porque a definição estava errada e a correção ensina algo sobre o problema.

**O que estava lá:**

```python
"persistent": not floor_hit and soc >= first_day_end - 1e-2,
```

Lê-se: *"nunca tocou no piso, e acabou a semana com pelo menos tanta bateria como tinha ao fim do
primeiro dia"*. A intenção é boa — arranca-se a 100%, portanto comparar com o fim do dia 1 remove
o transitório inicial.

**O que estava mal:** compara dois instantes concretos, e **cada um tem o tempo meteorológico que
teve nesse dia**.

| Ano | Colheita | Energia em falta | Horas no piso | Veredito antigo |
|---|---|---|---|---|
| 2016 | 9534 Wh | 0 | 0.0 | **sim** |
| 2017 | **9577 Wh** | 0 | 0.0 | **não** |

`[F]` **O 2017 colhia mais 43 Wh que o 2016, nunca deixava carga por alimentar, nunca tocava no
piso — e era declarado não persistente.** Falhava por 1.4 pontos de SoC, que numa bateria de
829 Wh são **12 Wh** sobre uma semana de 9577. A causa: o 2017 acaba o dia 1 em 0.7211 e o 2016 em
0.7061, portanto **o ano melhor arrancava a comparação de mais alto e era penalizado por isso.**

**A correção, com duas mudanças:**

```python
closing = [d["final_soc"] for d in per_day]
half = len(closing) // 2
drain = (sum(closing[:half]) / half
         - sum(closing[half:]) / (len(closing) - half))

"persistent": unmet_wh <= 0.0 and drain <= DRAIN_LIMIT,
```

**`not floor_hit` → `unmet_wh <= 0.0`.** O `floor_hit` dispara se o piso engatar num único passo de
15 minutos, mesmo sem faltar energia. O `unmet_wh` mede o que interessa: carga que a bateria não
conseguiu alimentar.

**Instante → médias das duas metades.** Deixa de depender do tempo de um dia específico.

**Os dois testes apanham falhas diferentes, e nenhum chega sozinho:**

| Critério | Apanha | Exemplo medido |
|---|---|---|
| `unmet_wh` | falha instantânea | dia 227: mergulha a 0.222 de SoC, dois pontos do piso, e recupera |
| `drain` | erosão sem falha | dia 196: seis dias planos, perde 12 pontos no sétimo |

O dia 227 tem `drain` de só +0.06 porque acaba alto — só o `unmet` o apanha. O dia 196 tem `unmet`
zero — só o `drain` o apanha.

**O limiar do `drain` é 0.015**, e a escolha está documentada: as janelas observadas separam-se em
dois grupos cinco vezes distantes, a segurar entre 0.001 e 0.007 e a escorrer entre 0.031 e 0.061.
O limiar fica no meio do fosso, sem nenhum caso a menos de um fator de dois. **Um valor anterior de
0.010 encostava ao grupo de baixo com 1.5× de margem**, ou seja fronteira a decidir por
arredondamento.

`[I]` **Limitação a declarar: o `drain` mede sete dias.** Uma erosão de meio ponto de SoC por dia
passa neste critério e mata a missão em dois meses. **A escala de tempo do critério é a escala da
janela.**

### C.3.8 A escada de critérios, que é melhor material que um veredito

| Critério | O que mede | Anos que passam |
|---|---|---|
| Potência sustentável > carga | a média fecha | **3 de 5** |
| `unmet_wh` = 0 | nunca faltou energia | **2 de 5** |
| `persistent` | nem faltou, nem escorreu | **2 de 5** |

**O 2018 é o exemplo concreto:** a média fecha com 50 W contra 45 de carga, e mesmo assim ficam
291 Wh por alimentar e 6.8 horas com a bateria no chão. **A energia chega na altura errada, não em
quantidade errada.**

É a demonstração medida de que um estudo de viabilidade não se faz com balanços médios, e o
`guia_bateria_v2.md` já dizia isso por outras palavras.

## C.4 O resultado de referência

```
colheita        6171.4 Wh
consumo         7560.0 Wh   (45 W × 24 h × 7 dias)
─────────────────────────
balanço        −1388.6 Wh
sustentável      36.73 W    contra uma carga de 45 W
energia em falta 1698.7 Wh
horas no piso      42.75 h
```

**Nota de reprodutibilidade.** Este baseline usa `ETA_CAMBER = 0.958`, o valor de 2020 que está no
`params.py`. A tabela de anos da Parte H usa o fator próprio de cada ano, e por isso a linha de
2020 aí mostra 6174 Wh — a diferença de 3 Wh é arredondamento entre 0.958 e 0.9584.

**A discriminação diária é o que revela o mecanismo:** o veredito é decidido por três dias nublados
a meio da janela, não por uma média. Guarda isto, porque é o que motiva a Parte H.

> `[!]` **A tabela diária precisa de ser regerada.** A versão anterior tinha colheitas de 1374,
> 1010, 687, 632, 528, 1182 e 1480 Wh, com SoC mínimo e horas no piso por dia. As colheitas escalam
> por 0.958, mas o SoC e as horas no piso não escalam linearmente. Regenerar com:
>
> ```bash
> python3 -c "
> from config import params
> from src.model.simulation import pvgis_daily_profiles, simulate_persistence
> from src.utils.pvgis import fetch_ghi_series, fetch_temp_series
> p = pvgis_daily_profiles(fetch_ghi_series(), fetch_temp_series(),
>                          params.SIM_START_DAY, params.SIM_N_DAYS)
> r = simulate_persistence(p)
> print(f\"{'dia':>4}{'colheita':>11}{'SoC min':>10}{'piso h':>9}{'defice':>9}\")
> for i, d in enumerate(r['per_day']):
>     print(f\"{i:>4}{d['generated_wh']:>10.0f} Wh{100*d['min_soc']:>9.1f}%\"
>           f\"{d['hours_at_floor']:>9.1f}{d['unmet_wh']:>9.0f}\")
> "
> ```

---

# PARTE D — O erro do fator de packing, e a lição

Esta parte conta um erro real, porque a lição é transferível — e porque **a correção deixou um
buraco que só se fechou dois meses depois**.

## D.1 O que estava errado

O modelo original tinha `PACKING_EFFICIENCY = 0.83`, com o comentário de que representava "perdas
de célula para array". Parecia inofensivo.

Mas o número tinha sido derivado assim:

```
275 W de pico do array  /  330 W de células brutas  =  0.833
```

Ou seja, era um **rácio entre uma medição a STC e uma medição ao solstício**, e portanto continha
três coisas ao mesmo tempo:

1. o packing geométrico verdadeiro
2. **a temperatura da célula**, nunca modelada explicitamente
3. **o MPPT**, que depois era multiplicado outra vez pelo `MPPT_EFFICIENCY`

## D.2 As três consequências

**Contagem dupla do MPPT.** O fator aparecia duas vezes na mesma cadeia.

**Área errada.** Usava `PANEL_AREA_M2 = 1.5`, que é área da asa, ou seja um parâmetro
aerodinâmico a fazer de parâmetro elétrico.

**E a pior: impedia a análise de sensibilidade.** O maior fator do estudo, o `η` de tracking, não
podia ser variado sozinho porque estava fundido com dois efeitos sem relação.

## D.3 A correção, e o que ela deixou de fora

```
antes:  P = G × área_asa × 0.22 × 0.83 × 0.95

depois: P = G × (84 × área_célula) × 0.2204 × f_temp(G,T) × 0.97 × 0.958 × 0.97 × 0.98
                    ▲                  ▲         ▲            ▲      ▲       ▲      ▲
                    │                  │         │            │      │       │      └ tracking
                    │                  │         │            │      │       └────── conversão
                    │                  │         │            │      └────────────── curvatura
                    │                  │         │            └───────────────────── mismatch
                    │                  │         └────────────────────────────────── temperatura
                    │                  └──────────────────────────────────────────── eficiência real
                    └─────────────────────────────────────────────────────────────── área real
```

`[F]` **O termo da curvatura não estava na correção original**, e devia. A decomposição tornou a
temperatura explícita e o MPPT explícito, e **retirou a geometria sem a repor**. O
`ETA_MISMATCH_WIRING = 0.97` é tolerância de fabrico e cablagem, não geometria de superfície.

A colheita esteve portanto **4% otimista** entre a correção do packing e agosto de 2026.

## D.4 A validação, e porque importa

O modelo corrigido dá fator térmico ponderado de **0.9695**. Uma implementação anterior,
documentada, dava **0.9674**. Duas passagens independentes, com dados horários reais, a **0.2%**
uma da outra.

Isso não prova que o modelo está certo. Prova que **não há erro de implementação**, o que é
diferente e é o que se pode provar sem hardware.

## D.5 As três lições

**Um fator de correção único que "afina o resultado" é sinal de alarme.** Costuma esconder física
que não foi modelada, e impede a análise de sensibilidade.

**Decompor um fator agregado pode perder um termo.** Quando se separa um número em partes, é
preciso verificar que as partes multiplicam ao todo. Aqui não se verificou, e a geometria caiu.

**Verifica sempre que o rácio entre o antes e o depois é o fator que puseste.** Foi assim que se
apanhou, no dia em que a curvatura entrou, um `ETA_MISMATCH_WIRING` duplicado no `panel.py`: os
números diziam ×0.929 e a constante dizia 0.958. É uma divisão, e apanha uma classe inteira de
erros.

## D.6 O epílogo, que é a quarta lição

Este erro foi corrigido **num ramo do git que nunca foi fundido**, e ficou três semanas fora do
`main`. Durante esse tempo:

- os números do relatório não eram reproduzíveis a partir do código
- o modelo corrigido existia mas ninguém que clonasse o repo o obtinha
- e escreveu-se uma segunda implementação do zero, pior, por não se saber que a primeira existia

**Um resultado que não está no ramo principal não existe.**

---

# PARTE E — O modelo de controlo (`cv_loop_model.py`)

## E.1 O que faz

Constrói a função de transferência da malha completa e avalia margens, crossover e assentamento
em quatro pontos de operação.

A derivação está no guia de controlo. Aqui interessa o que o módulo produz.

## E.2 A estrutura

```python
plant(w, v0, ipv, g, rl)     # função de transferência da planta
notch(w)                      # notch fixo a 1040 Hz
sensor(w)                     # polo do divisor a 1672 Hz
loop_gain(...)                # produto de tudo, com atraso
margins(...)                  # crossover, margem de fase
settling_time(...)            # resposta ao degrau, no tempo
```

Cada função tem um interruptor (`use_notch`, `use_sensor`, `use_delay`), o que permite isolar a
contribuição de cada elemento. É essa capacidade que produziu os resultados abaixo.

## E.3 Os quatro pontos de operação

Não é uma escolha arbitrária: são os quatro cantos do envelope onde a planta se comporta de forma
qualitativamente diferente.

| Ponto | `V_pv` | `g` | Carácter |
|---|---|---|---|
| MPP | 48.0 V | 0.12 S | nominal |
| perto de Voc | 58.1 V | 1.0 S | painel como fonte de tensão |
| baixa tensão | 36.5 V | 0.042 S | baixa irradiância |
| perto de Isc | 25.9 V | 0.005 S | painel como fonte de corrente |

## E.4 As conclusões

**Estabilidade fechada.** O ganho de malha decresce monotonicamente acima do crossover e nunca
volta a 0 dB. Mesmo no pior caso (sem notch, `R_L` pessimista), a margem na ressonância é
−7.7 dB.

**O notch é seguro, não necessidade.** Compra 21 dB no MPP mas a margem sem ele já é 8.4 dB.

**O damper não serve para o que se pensava.** Corta o pico da planta em 23 dB e não melhora a
malha. O seu valor é contra a interação com o cabo do painel, não estabilidade de malha.

**Ganho fixo é adequado.** Crossover varia 4.4 vezes (29 a 129 Hz) e a malha aguenta em todo o
lado.

**O assentamento excede o período do P&O a baixa irradiância**, 20.8 ms contra 10 ms.

## E.5 O erro que este módulo apanhou

Numa sessão anterior usou-se `R_L = 11.8 mΩ`, ou seja **apenas o DCR do indutor**. O parâmetro é a
resistência série de todo o ramo: DCR a quente mais shunt mais Rds_on mais cobre, dando 23.1 mΩ.

O erro subestimava o amortecimento por um fator de dois e produzia um pico de ressonância de
32.4 dB em vez dos 27.2 reais.

## E.6 E o que este módulo respondeu depois

A `anchor_integrator_gain()` deste ficheiro devolve `2π·f_c / |P(0)|`, o que fixa a convenção de
unidades do projeto inteiro: **os ganhos integrais são em tempo contínuo**.

Foi por reprodução dessa função que se verificou o `KI_CC` do firmware, que estava em aberto no
guia de controlo. `KI_CC = ω_c / |∂i_L/∂d|` a 500 Hz dá **9.66399**, uma década acima do limiar de
estagnação de 0.3 a 1.0.

---

# PARTE F — O modelo de sombreamento (`pdu_shading.py`, `pdu_camber.py`)

## F.1 A pergunta

O P&O sobe a colina. **Se houver mais que uma colina, fica na primeira.**

Sob irradiância uniforme a curva P-V tem um máximo único. Sob sombreamento parcial, os díodos de
bypass criam vários máximos locais. O P&O prende-se num deles?

## F.2 O modelo

String de 84 células em grupos com díodo de bypass. O P&O corre em malha fechada a partir de
tensão alta, como no arranque real.

**O núcleo do cálculo foi vetorizado** em agosto de 2026 e verificado contra a versão original
com laço: idênticos a 6e-16 com a mesma resolução de grelha. O `string_voltage` escalar continua
no ficheiro como formulação legível do modelo e como referência do teste.

## F.3 O resultado do lock-up

| Cenário | Picos na curva P-V | MPP global | O P&O assenta em | Captura |
|---|---|---|---|---|
| Uniforme (1.0/1.0) | 251 W @ 48 V | 251 W | 47.6 V, 251 W | **100%** |
| Sombra ligeira (1.0/0.6) | 123 W@23 V, 163 W@48 V | 163 W @ 48 V | 47.7 V, 163 W | **100%** |
| Sombra profunda (1.0/0.2) | 123 W@23 V, 52 W@45 V | **123 W @ 23 V** | 45.3 V, 52 W | **42%** |

**O lock-up reproduz-se e é grande.** Na sombra profunda o MPP global salta para o lado de baixa
tensão: o grupo iluminado sozinho, com o sombreado em bypass, bate os dois grupos limitados pela
corrente do sombreado. O P&O, a descer de Voc, prende-se no pico local de alta tensão e **perde
58%**.

## F.4 O que não resolve

**A re-ancoragem não ajuda.** Testado com e sem: 42.1% nos dois casos. A re-ancoragem dispara em
transitórios temporais, e o sombreamento estático não tem transitório.

**A condutância incremental também não.** Tem exatamente o mesmo problema de máximo local. A
alternativa que resolveria é **MPPT de procura global**, com varrimento periódico de toda a gama
de tensão.

`[F]` **Escrita e verificada em HITL a 29 de agosto de 2026, e resolve — com uma condicao.** Sob a
topologia decidida de 3x28 a captura passa de 33.4% para 100% em sombra funda, e a perda de
seguimento vai a zero nos seis cenarios.

**Sob 2x42 nao resolve nada, e a razao nao e do algoritmo.** O pico global fica a 23.8 V, abaixo do
`V_bus/D_MAX` de 26.67 V: um buck nao eleva 23.8 V para um barramento de 24 V, portanto o ponto
esta fora do envelope fisico e nenhum varrimento o alcanca. **A procura global e o alinhamento dos
grupos com os paineis sao inseparaveis** — cada um sozinho nao muda a colheita.

## F.5 O que a análise geométrica fechou

`[I]` A análise da plataforma de referência (asa retangular, três painéis, 7° de diedro só nos
exteriores) mostra que a condição de lock-up profundo exige **a asa quase de perfil para o sol**,
a produzir ~18% do pico. Perder 58% disso são ~10% do pico, e só em instantes específicos.

`[F]` **O alinhamento dos grupos com os painéis remove o mecanismo em vez de o mitigar.** Um
díodo não faz nada contra desajuste dentro do seu próprio grupo, e a divisão pela linha central do
avião punha meio painel central em cada grupo.

## F.6 E o eixo que faltava: a curvatura

O `pdu_camber.py` acrescenta o desajuste **ao longo da corda**, que os modelos acima não tratavam.
A física está descrita em C.3.2; aqui interessam duas conclusões que são de sombreamento e não de
energia.

**Abaixo de ~20° de elevação solar o bypass dispara.** Uma previsão preliminar dizia que nunca
dispararia, com base no rácio de 0.2 necessário para haver dois picos. Estava errada: a dispersão
de inclinação ao longo da corda é de 16.5°, mais do dobro dos 7° do diedro, portanto o mecanismo
morde muito mais cedo — a 70° de zénite em vez de 80°.

**A topologia ajuda, e não o suficiente.** Com a string ordenada painel a painel e fileira a
fileira, o 3 × 28 põe as duas fileiras no mesmo grupo e o 6 × 14 separa-as. A sol rasante isso vale
+168%. Mas ao fim do dia:

| Topologia | `η_camber` diário |
|---|---|
| 2 × 42 | 90.05% |
| **3 × 28 (decidido)** | **90.01%** |
| 6 × 14 | 91.02% |

**O 6 × 14 compra 1.0 ponto percentual**, contra o dobro dos díodos e o dobro dos pontos de falha
numa asa construída por outra pessoa. **A decisão mantém-se, agora com a diferença quantificada.**

---

# PARTE G — Os varrimentos de premissas (`sensitivity.py`)

## G.1 A pergunta

**O comportamento do conversor move o veredito tanto quanto a incerteza nas outras premissas?**

Só se sim é que a forma forte da tese ("o conversor decide a viabilidade") se sustenta.

## G.2 A distinção que estrutura o módulo

O ficheiro separa dois tipos de eixo, e a separação é deliberada:

**Eixos de incerteza** são quantidades que ninguém escolheu e ninguém mediu: mismatch, curvatura,
NOCT, tracking, conversão, capacidade da bateria. Carregam barras de erro.

**Eixos de decisão** são escolhas: a carga de voo, a janela de missão. Não carregam barras de
erro, carregam consequências.

**Ranquear uma escolha contra uma premissa não medida numa só tabela implicaria que são
comparáveis, e não são.**

## G.3 Como funciona

```python
@contextmanager
def _overridden(**overrides):
    # substitui atributos do módulo params, corre, repõe
```

As closures de geração leem os parâmetros no momento da chamada, portanto os perfis de
irradiância constroem-se uma vez e reutilizam-se em todos os casos.

## G.4 O resultado

Baseline: colheita 6171 Wh, défice 1699 Wh, sustentável 36.73 W.

**Eixos de incerteza:**

| Eixo | Défice baixo | alto | Amplitude | Sustentável |
|---|---|---|---|---|
| **curvatura** | 1937 | 1698 | **239 Wh** | 34.5 a 36.8 W |
| mismatch/wiring | 1829 | 1639 | **190 Wh** | 35.6 a 37.5 W |
| capacidade da bateria | 1766 | 1629 | 138 Wh | 36.7 a 36.7 W |
| conversão | 1792 | 1678 | 114 Wh | 36.0 a 37.1 W |
| tracking | 1792 | 1678 | 114 Wh | 36.0 a 37.1 W |
| NOCT | 1691 | 1777 | 86 Wh | 37.1 a 36.0 W |

**Eixo de decisão:**

| Eixo | Défice baixo | alto | Amplitude |
|---|---|---|---|
| carga de voo (40 a 50 W) | 1120 | 2402 | **1282 Wh** |

## G.5 A normalização, e o que ela revelou

O ranking acima depende das larguras de banda escolhidas. Normalizando por ponto percentual:

| Eixo | Banda | Wh por pp |
|---|---|---|
| curvatura | 6.0 pp | **39.8** |
| mismatch/wiring | 5.0 pp | 38.0 |
| conversão | 3.0 pp | 38.1 |
| tracking | 3.0 pp | 38.1 |
| capacidade da bateria | 7.6 pp | 18.1 |
| NOCT | 15.0 pp | **5.7** |

`[F]` **Os quatro fatores multiplicativos dão praticamente o mesmo por ponto percentual.** Tinham
de dar: todos multiplicam a colheita da mesma maneira, e as diferenças residuais vêm da
não-linearidade do piso da bateria. **É uma validação do modelo que saiu de graça.**

E dá a leitura honesta: **a curvatura lidera as incertezas não por ser mais sensível, mas por ter
a banda mais larga.** Está em primeiro porque a incerteza genuína é maior, não porque o sistema
reaja mais a ela. Isso é bem mais defensável que "a curvatura é o fator dominante".

**Uma versão anterior do módulo tinha um veredito automático** que somava os dois eixos do
conversor e os comparava com o maior dos outros. Foi removido, porque era artefacto: somar dois
eixos de uma categoria contra um só de cada outra é assimetria da função, não propriedade dos
dados.

## G.6 As duas conclusões

**O NOCT tem a banda mais larga e a menor sensibilidade.** De 40 a 55 °C o veredito move 86 Wh.
Ou seja, a temperatura da célula é o parâmetro sobre o qual podes estar mais errado sem
consequência. Isso **fecha uma limitação declarada** do estudo: continua não mensurável, mas passa
a não mensurável e irrelevante.

**A capacidade da bateria move 138 Wh sem alterar a colheita.** É o único eixo em que a potência
sustentável não se mexe (36.7 W nos dois extremos). Atua pelo armazenamento, não pela captação.

---

# PARTE H — Os varrimentos de janela e ano

## H.1 A fragilidade que motivou isto

Recorda a Parte C.4: **três dias nublados a meio da janela decidem o veredito.**

E o baseline usa `SIM_START_DAY = 258` com o ano **2020 apenas**. Amostra de um, de um.

## H.2 O varrimento de tilt (`tilt_sensitivity.py`)

Primeiro, um resultado que veio antes e aponta na mesma direção.

| Ângulo | Colheita | Défice |
|---|---|---|
| 0° (baseline) | 6171 Wh | 1699 Wh |
| 20° | 6778 Wh | 1573 Wh |
| 40° | 6873 Wh | 1637 Wh |

**Mais 702 Wh de colheita a 40° e o défice melhora 62 Wh.** E 20° bate 40° apesar de colher menos.

`[I]` A explicação: a colheita extra chega ao meio-dia, quando a bateria já está cheia, e
perde-se. **O gargalo não é colher mais, é armazenar.**

**Duas limitações declaradas, e a segunda é nova.** Um tilt fixo não é fisicamente representativo
de um UAV em manobra, e o horizontal é o baseline defensável. E o `ETA_CAMBER` é derivado para
array horizontal: nos dados de plano inclinado o `camber_factor.py` dá 0.954 aos 20° e 0.950 aos
40°, portanto **as linhas inclinadas levam um fator meio ponto generoso demais**.

Repara também que **os 40° colhem mais que os 20° e mesmo assim passam mais tempo no piso** (41.75
contra 39.75 horas). O limite superior de colheita não é limite superior de desempenho.

## H.3 O varrimento de janela (`window_sweep.py`)

Início de janela ao longo da época de incêndios, ano 2020:

| Dia | Colheita | Sustentável | Défice | Persiste |
|---|---|---|---|---|
| 181 (jun) | 13843 Wh | **82.4 W** | 0 | **sim** |
| 196 | 12265 | 73.0 W | 0 | não |
| 212 (jul) | 12557 | **74.8 W** | 0 | **sim** |
| 227 | 9175 | 54.6 W | 390 | não |
| 243 | 10717 | 63.8 W | 0 | **sim** |
| **258 (set)** | **6171** | **36.7 W** | **1699** | não |
| 273 | 6334 | 37.7 W | 1433 | não |
| 288 (out) | 5293 | 31.5 W | 1886 | não |

**Fator de 2.6 entre junho e outubro. Dispersão de 1886 Wh.**

Repara no dia 196: colheita de 12265 Wh, zero energia em falta, e mesmo assim não persiste. Seis
dias planos e o sétimo perde 12 pontos de SoC. **A semana fecha à custa de gastar reserva**, que é
exatamente o que o critério de `drain` existe para apanhar.

## H.4 O varrimento de ano

Mesma janela (dia 258), cinco anos, **com o `ETA_CAMBER` próprio de cada um**:

| Ano | Colheita | Sustentável | Défice | Persiste |
|---|---|---|---|---|
| 2016 | 8830 Wh | **52.6 W** | 0 | **sim** |
| 2017 | 8918 | **53.1 W** | 0 | **sim** |
| 2018 | 8411 | 50.1 W | 291 | não |
| 2019 | 6187 | 36.8 W | 1255 | não |
| **2020** | **6174** | **36.8 W** | **1699** | não |

**Dispersão de 1699 Wh**, ou seja **maior que o próprio défice de 1389 Wh que o baseline reporta.**

**Porque é que o fator varia por ano.** Depende da fração difusa, e essa é o que separa um ano
limpo de um nublado — 26% em 2016 contra 56% em 2020. Manter o fator do ano de referência
subestimaria a penalização precisamente nos anos que fecham.

**E porque é que isso aperta o argumento.** Os anos limpos perdem 7.4% e os nublados 4.2%,
portanto os dois extremos aproximam-se. A dispersão de potência sustentável passa de 19 W para
**16 W**. Continua enorme face aos 45 W de carga, mas o número muda e o mecanismo merece uma
frase: **é correlação física, não coincidência.**

## H.5 A conclusão que muda a tese

**O ano 2020, que é o baseline, é um dos dois piores da amostra.** Três dos cinco anos dão 50 a
53 W sustentáveis, acima da carga de 45 W.

A dispersão meteorológica é **sete vezes maior** que a maior incerteza de modelo (239 Wh), e
**três vezes e meia maior** que a sensibilidade à área do array (471 Wh), que é o eixo mais
sensível de todos e não é uma incerteza — ver J.1.1.

Ou seja: **a barra de erro da meteorologia engole o resultado inteiro.** O défice de 1389 Wh não é
o valor esperado, é uma amostra de um dos anos maus.

---

# PARTE I — As verificações de hardware

Módulos menores, cada um a fechar uma pergunta de dimensionamento.

| Módulo | Pergunta | Resultado |
|---|---|---|
| `inductor_envelope.py` | que corrente o indutor aguenta em função do ambiente? | envelope térmico, com a barreira de saturação separada |
| `cap_check.py` / `run_cap_check.py` | limitar a potência de entrada custa energia? | **0.0 Wh curtados**; ver abaixo |
| `cap_sizing.py` | os condensadores de entrada, saída e bootstrap chegam? | dimensionamento verificado |
| `current_conditions.py` | as condições de corrente estão coerentes? | limites e proteção verificados |

## I.1 O cap-check, fechado com um número

O array tem ~275 W de pico nominal, mas **na janela de setembro o máximo que a colheita atinge é
188 W** — porque a irradiância de meados de setembro nunca chega perto de 1000 W/m² no plano
horizontal, e ainda leva temperatura e a cadeia de perdas por cima.

`[F]` **A margem entre o pico da colheita e o limite do conversor é de 1.8 vezes** (336 W contra
188 W). Em julho, com 12557 Wh na janela, um teto de 250 W também nunca engata.

`[I]` **O dimensionamento do conversor não é constrangimento à missão em nenhuma janela testada.**
Confiança alta. É uma afirmação boa para o relatório porque é negativa e específica: não "o
conversor chega", mas "o conversor tem 1.8× de folga sobre o pico real e o cap nunca engata".

**Ressalva:** isto é potência média por passo de 15 minutos, não pico instantâneo. Um bordo de
nuvem com realce pode passar dos 188 W durante segundos. Para o cap-check da missão é irrelevante;
para o dimensionamento térmico do conversor não é, e essa é a coluna do `inductor_envelope.py`.

---

# PARTE J — O que tudo isto concluiu

## J.1 A ordem das alavancas, corrigida

| Fator | Impacto | Tipo | Quem controla |
|---|---|---|---|
| **Janela de missão** | **1886 Wh** | decisão | especificação |
| **Ano (meteorologia)** | **1699 Wh** | irredutível | ninguém |
| **Carga de voo** (40 a 50 W) | **1282 Wh** | decisão | trajetória (João) |
| **Área do array, 86 → 75%** | **471 Wh** | **premissa, agora com fonte** | **ver J.1.1** |
| Curvatura do perfil | 239 Wh | incerteza | geometria da asa |
| Mismatch e cablagem | 190 Wh | incerteza | fabrico da asa |
| Capacidade da bateria | 138 Wh | incerteza | especificação |
| η de conversão | 114 Wh | incerteza | **bancada (tu)** |
| η de tracking | 114 Wh | incerteza | **HITL (tu)** |
| NOCT | 86 Wh | incerteza | premissa, irrelevante |
| Envelope térmico | 0 Wh | fechado | — |

### J.1.1 A área do array pesa o dobro da maior incerteza, e não é uma incerteza

`[F]` **Medido a 20 de agosto.** Baixar o array de 1.288 para 1.125 m² — isto é, de 86% para os 75%
que o Saloio et al. 2023 usa — custa **471 Wh** sobre a janela e desce a potência sustentável de
36.79 para 32.09 W. **Vira 2016 e 2017 de persistente para não persistente.**

| Packing | Área | Não suprido | Sustentável |
|---|---|---|---|
| 86% | 1.290 m² | 1698 Wh | 36.79 W |
| 82% | 1.230 m² | 1877 Wh | 35.08 W |
| 78% | 1.170 m² | 2047 Wh | 33.37 W |
| 75% | 1.125 m² | 2169 Wh | 32.09 W |
| 70% | 1.050 m² | 2401 Wh | 29.95 W |

Escala linearmente: `36.79 × 0.75/0.86 = 32.08`. É fator puro sobre a colheita, sem interação com o
critério de persistência.

**Mas não entra na lista de incertezas, e a razão importa.** A asa é a da AtlantikSolar. O relatório
do ETH (Oettershagen, *arXiv:1703.07385*, Tabela 1) dá as seis áreas de módulo do AS-2:
`4 × 0.184 + 2 × 0.307 = 1.350 m²`, que fecha com `88 × 0.015333 = 1.349 m²`.

`[F]` **Este projeto usa 1.288 m², ou seja 95.4% de uma área demonstrada em 81.5 horas de voo
contínuo.** A premissa é conservadora face a hardware que voou, não otimista, portanto os 471 Wh
são sensibilidade e não banda de erro.

### J.1.2 E o NOCT é pessimista em ~356 Wh, medido contra voo

`[F]` **O mesmo relatório mede em voo, à velocidade de cruzeiro e perto da insolação máxima, uma
subida de temperatura de módulo de ~12 K sobre o ar ambiente** — `ΔT_max ≈ 12 °C` na eq. (10).

| | ΔT a 1000 W/m² |
|---|---|
| Modelo NOCT deste projeto, 45 °C | **31.2 K** |
| Medido em voo, AtlantikSolar AS-2 | **12.0 K** |

Com o coeficiente de `0.3%/K` da folha de dados, os 19.2 K de diferença valem **5.78% da colheita**,
ou **~356 Wh** sobre a referência de 6171 Wh. **É maior do que a maior incerteza de modelo declarada
e está do lado conservador:** o NOCT assume 1 m/s de vento e a asa vai a 8 a 10 m/s.

`[I]` **Não trocar o NOCT por 12 K.** Um ponto de voo não é uma curva, e o ambiente e a altitude
diferem. **Declarar o conservadorismo com o número** — um modelo que se sabe pessimista em ~356 Wh,
e que o diz, é mais defensável do que um que acerta por acaso.

`[I]` **A lição vale mais do que o número.** O comentário do `params.py` dizia "86% de uma asa de
1.5 m²" — e nem a percentagem nem a área de asa estavam definidas em lado nenhum, nem lidas por
coisa alguma. **Uma afirmação órfã a sustentar o eixo mais sensível do modelo inteiro.** Só se viu
ao procurar a fonte.

## J.2 A afirmação que já não se sustenta

A forma forte, **"o conversor decide a viabilidade"**, não sobrevive aos dados. Os dois eixos do
conversor somam 228 Wh contra 1886 Wh da janela.

E a afirmação *"sustentável abaixo do piso, logo a missão não sustenta voo nivelado em setembro"* é
verdade para 2019 e 2020 e **falsa para 2016, 2017 e 2018.**

## J.3 A que se sustenta

> A viabilidade não é uma propriedade da aeronave, é uma propriedade do par janela-ano. Em meados
> de setembro a potência sustentável varia entre 37 e 53 W conforme o ano, contra uma carga de
> 45 W, portanto **o veredito muda de sinal dentro da variabilidade meteorológica normal**. Em
> julho a missão fecha com folga em todos os anos testados.
>
> As incertezas de modelo, todas abaixo de 239 Wh, são uma ordem de grandeza menores que essa
> dispersão. Entre elas nenhuma domina, e as duas maiores são geométricas, resolúveis só quando a
> asa existir.
>
> E a média não chega como critério. O ano 2018 tem potência sustentável acima da carga e mesmo
> assim deixa 291 Wh por alimentar, com 6.8 horas de bateria no chão, porque **a energia chega na
> altura errada e não em quantidade errada.**
>
> O maior fator que **esta coluna consegue medir** é o η de tracking, e o HITL é o único
> instrumento que o mede. A questão em aberto é se o sombreamento parcial o promove de comparável
> a dominante, o que decide entre as duas leituras do orçamento.

`[I]` Confiança alta. Isto é mais forte que o veredito binário, e não enfraquece a tua coluna:
explica **porquê** o tracking é o que importa medir apesar de não dominar, que é por ser o único
que tu controlas e o único que só tu podes quantificar.

## J.4 Uma convergência independente que vale citar

A tese do Parada (LEEUAV, IST 2016) obtém, para o mesmo tipo de missão, **7.5 h de autonomia no
equinócio de março contra quase 10 h no de setembro** — 33% de variação só pela altura do ano.

**A tese atribui isso ao ângulo de incidência solar, e está errada.** Pelas equações da própria
tese, o fator de excentricidade da órbita dá 1.0081 em março contra 0.9938 em setembro, ou seja **a
geometria favorece março em 1.4%**. A causa real está na matriz de índice de céu limpo que ele
publica e não interroga: setembro é sistematicamente mais limpo, e a diferença concentra-se de
manhã.

**Ou seja: uma convergência independente com a conclusão central deste trabalho, cujo autor
diagnosticou mal a causa.** E a causa correta é precisamente a tese aqui defendida.

Mais forte ainda: o Parada declara o projeto convergido *"se a autonomia ultrapassar as 8 horas em
pelo menos um dos equinócios"*, porque o requisito não especificava qual. Com as duas baterias de
projeto, março dá 7h34 e não cumpre. **Um projeto de UAV solar do IST declarou-se convergido
escolhendo o equinócio favorável.**

## J.5 E a recomendação acionável

Se a pergunta é "o que tornaria a missão viável", a resposta que sai destes varrimentos é:
**voar em julho, ou reduzir a carga**. Não mais painel nem melhor tracking.

`[I]` **Ressalva importante sobre a bateria.** Poderia parecer que mais bateria resolve, dado que
o gargalo é armazenamento. Mas mais bateria é mais massa, e mais massa é mais potência de voo.
Ordem de grandeza: 1.5× de bateria são +1.7 kg num avião de 6.93 kg, ou seja +25% de massa. Com
`P ∝ W^1.5`, a carga passaria de 45 para ~63 W. **Ganhas 415 Wh de armazenamento uma vez e perdes
431 Wh todos os dias.** Perde no primeiro dia.

O acoplamento massa-potência é da coluna do João e é a pergunta de interface que fecha isto.

---

# PARTE K — Os limites honestos

Seis coisas que estas simulações assumem e não podem verificar sozinhas.

**1. O NOCT.** É premissa de catálogo, para um módulo livre. A asa integrada bloqueia convecção
por trás, e os 8 a 9 m/s de cruzeiro dão convecção forçada muito melhor que o 1 m/s da convenção.
Os dois efeitos puxam em sentidos opostos. `[F]` Mas o varrimento mostra que **não interessa**: de
40 a 55 °C o veredito move 86 Wh.

**2. O η de tracking em voo real.** O modelo usa um número; o HITL mede-o contra transitórios
sintéticos, não contra um perfil de missão medido em voo.

**3. O Rth real do conversor.** O envelope assenta no Rth de catálogo. A bancada aproxima-o, mas o
valor de voo depende da montagem final.

**4. O mismatch e cablagem.** É uma tolerância de engenharia, não uma medição. Só se fecha com a
asa construída.

**5. A curvatura, e é a maior das duas geométricas.** O perfil real da asa não é conhecido — o
fator assenta num NACA de 4 dígitos com 5% de curvatura, que é estimativa da classe. E o layout de
duas fileiras é **derivado das contagens, não lido de uma fonte**. A banda defensável é 86 a 94%,
e o valor central de 0.958 depende também da fração difusa da janela.

**6. E a amostra meteorológica.** Cinco anos num local. É melhor que um, e continua a ser uma
amostra pequena para uma quantidade cuja dispersão domina o resultado.

---

## Se só memorizares cinco coisas

1. **O modelo integra o balanço de energia ao longo de 7 dias com física explícita**, e o resultado
   central não é "fecha ou não fecha", é o **ranking de alavancas**.
2. **A janela de missão e o ano dominam tudo**, com 1886 e 1699 Wh, contra 239 Wh da maior
   incerteza de modelo. O veredito muda de sinal dentro da variabilidade meteorológica normal.
3. **A média não chega como critério.** O ano 2018 fecha em potência sustentável e mesmo assim
   deixa 291 Wh por alimentar. A energia chega na altura errada, não em quantidade errada.
4. **Decompor um fator agregado pode perder um termo.** O fator de packing escondia temperatura,
   MPPT e geometria; a correção repôs os dois primeiros e deixou o terceiro cair, e a colheita
   esteve 4% otimista até isso ser apanhado.
5. **Um resultado que não está no ramo principal não existe.** O modelo corrigido esteve três
   semanas fora do `main` e os números do relatório não eram reproduzíveis.
