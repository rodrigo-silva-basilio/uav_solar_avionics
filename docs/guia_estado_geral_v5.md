# Onde estamos — guia geral do projeto

**Versão:** 4, 15 de agosto de 2026. Substitui a v3 de 7 de agosto.

**Estado:** placa em produção, modelo fechado, firmware escrito e testado, **e o HITL correu**. A
eficiência de tracking deixou de ser previsão e passou a número medido. O orçamento de ciclos da
interrupção está medido no Nucleo.

**O que mudou nesta versão, e é substancial.** O HITL fechou o gate de 27 de agosto **doze dias
antes do prazo**, e ao fazê-lo **encontrou quatro defeitos de firmware** que as verificações
automáticas não viam — um deles teria feito o UAV descolar sem colher nada. A interface com o João
desbloqueou: o acoplamento massa-potência, que estava em aberto desde o início, **é agora
calculável**, e a resposta contraria a recomendação óbvia.

Este documento é a cola entre os outros. Explica **o que é o projeto, qual é o objetivo real, onde
estás no cronograma, o que mudou, e o que vem a seguir**. Lê primeiro para a visão geral, ou por
último para consolidar.

---

## Índice

| Parte | Assunto |
|---|---|
| **A** | O projeto e o objetivo real |
| **B** | As duas colunas e a interface |
| **C** | A cadeia lógica que liga tudo |
| **D** | Onde estás, em detalhe |
| **E** | O cronograma |
| **F** | O que mudou na tese, e porquê |
| **G** | Os próximos passos, por ordem |
| **H** | Os riscos |
| **I** | **O que o HITL encontrou** |
| **J** | Como falar disto |

---

# PARTE A — O projeto e o objetivo real

## A.1 Na superfície

Estudo de viabilidade de um UAV movido a energia solar, para vigilância de incêndios na Pampilhosa
da Serra. A ideia romântica: um avião que voa dias seguidos sem aterrar, alimentado pelo sol de dia
e por bateria de noite.

## A.2 O objetivo real

Ser honesto sobre isto molda todas as decisões.

**Não estás a construir um avião que voa.** Estás a produzir:

1. Um **relatório de tese individual** que demonstra que sabes projetar, construir e caracterizar um
   sistema de eletrónica de potência real, e raciocinar quantitativamente sobre ele.
2. Uma **carta do orientador** (Alexandre Athayde) para candidaturas a mestrados no estrangeiro.

O que os avaliadores procuram não é um avião que voe. É **evidência de que fazes engenharia a
sério**: decisões justificadas, erros próprios apanhados, incertezas quantificadas, e honestidade
sobre limites.

Um estudo de viabilidade rigoroso que conclui "não fecha, e eis exatamente porquê e por quanto" vale
mais que uma demonstração que esconde os problemas.

## A.3 E há camadas que se foram acrescentando

**A segunda camada, de julho:** descobriste que o teu próprio enquadramento estava errado. A tese
assumia que a viabilidade era dominada pelo conversor; os varrimentos mostram que é dominada pela
janela de missão e pela meteorologia, com o conversor uma ordem de grandeza abaixo.

**A terceira, de 6 de agosto:** trabalho anterior do IST convergiu independentemente com essa
conclusão, e o autor diagnosticou mal a causa. Ver F.5.

`[F]` **E a quarta apareceu a 15 de agosto, com o HITL a correr.** O instrumento que existia para
*medir* uma grandeza acabou por **encontrar defeitos**, e a taxa foi alta: um único estímulo expôs
três, um deles não reproduzível.

`[I]` **Isto é material de tese com valor próprio**, e vale perceber porquê. A Parte F argumentava
que o HITL é o único instrumento capaz de medir a eficiência de tracking — um argumento
metodológico, correto mas abstrato. **A Parte I é a demonstração.** Um leitor cético do argumento
não fica cético da demonstração.

---

# PARTE B — As duas colunas

```
┌──────────────────────────────┐      ┌──────────────────────────────┐
│  A TUA COLUNA                │      │  A COLUNA DO JOÃO ABECASIS   │
│  Eletrónica de potência      │      │  Otimização de trajetória    │
│  e controlo                  │      │                              │
│                              │      │                              │
│  • modelo de energia         │◄────►│  • perfil de consumo de voo  │
│  • conversor (a placa)       │      │  • envelope de manobra       │
│  • controlo e MPPT           │      │  • acoplamento massa-potência│
│  • HITL e bancada            │      │                              │
└──────────────────────────────┘      └──────────────────────────────┘
        orientadora:                          orientador:
     Alexandra Moutinho                      André Marta
              mentor do dia a dia: Alexandre Athayde
```

## B.1 A interface, e o que se desbloqueou a 15 de agosto

| Item | Sentido | Estado |
|---|---|---|
| Perfil de consumo de voo | João → tu | **resolvido**: 45 W a 8.6 m/s inclui propulsão e sistema |
| Envelope de manobra | João → tu | fechado |
| **Acoplamento massa-potência** | João → tu | **calculável, ver B.2** |
| η de tracking vs taxa de manobra | tu → João | **medido, ver B.3** |
| **Cadeia de colheita** | os dois | **divergência encontrada, ver B.4** |

## B.2 O acoplamento massa-potência, finalmente quantificado

`[F]` Os ficheiros YAML que o João enviou a 15 de agosto contêm o que faltava: densidade energética
da bateria, massa máxima de descolagem, e os coeficientes aerodinâmicos.

**O cálculo, com os números dele:**

| | |
|---|---|
| Massa total atual | 6.93 kg |
| Massa máxima de descolagem | 7.5 kg |
| **Folga estrutural** | **0.57 kg** |
| A 251 Wh/kg, em energia | **+143 Wh**, ou +20% da bateria |
| Custo em potência a 8.6 m/s | **+2.61 W**, só por arrasto induzido |
| **Em 7 dias** | **+438 Wh de consumo contra +143 Wh de capacidade** |

`[I]` **Isto mata a recomendação óbvia, e é importante perceber a subtileza.** Os varrimentos
apontam o armazenamento como gargalo, o que sugeriria mais bateria. Mas encher a folga estrutural
custa três vezes mais energia do que acrescenta em capacidade.

**A ressalva importa: capacidade e energia não são a mesma moeda.** Mais bateria não gera energia,
permite **atravessar a noite**. Se o gargalo for travessia noturna e não balanço total, os 143 Wh
podem valer mais do que os 438 Wh custam.

**Só o teu modelo de sete dias responde**, e agora tens os dois números para o correr. Essa corrida
será **o primeiro resultado verdadeiramente conjunto das duas colunas**: a massa vem dele, o veredito
vem de ti.

## B.3 O η de tracking, medido e entregue

`[F]` Deixou de ser pendente. **Quatro números, dependentes da condição:**

| Condição | η de tracking |
|---|---|
| Assente, condições constantes | **99.99%** |
| Manobra a 30°/s (0.26% por 10 ms) | **99.76%** |
| Bordo de nuvem (5% por 10 ms) | **96.24%** |
| Bordo de nuvem a 100 W/m² e 60 °C | **93.93%** |

`[I]` **Não há um valor único, e isso é o resultado, não uma falha.** O tracking não custa nada em
regime quase-estacionário; o que custa é a **taxa de variação da irradiância**. E a baixa
irradiância custa mais 2.31 pontos sob a mesma taxa, porque a malha de tensão assenta em 20.8 ms
contra um período de seguidor de 10 ms — o seguidor perturba antes de a malha ter acabado de
responder.

## B.4 A cadeia de colheita divergiu, e há um erro do lado dele

`[F]` **O YAML do João decompõe a cadeia como célula 0.235 × camber 0.90 × MPPT 0.95 = 0.2009**, e
isso dá 281 W contra os 280 W de pico publicados. Parece validado.

**Mas os 280 W publicados são o pico do array, e já incluem o empacotamento.** A conta verdadeira:
1.4 m² × 0.235 = **329 W de células** contra 280 W de array, portanto **o packing vale 0.851**.

E 0.90 × 0.95 = 0.855. **O camber e o MPPT dele estão a multiplicar ao valor do packing por
coincidência**, e o packing propriamente dito não está em lado nenhum.

`[I]` **Consequência direta:** se ele substituir pelos teus números medidos — camber 0.958, MPPT
0.9976 — obtém 0.2246, ou **314 W, 12.3% acima do pico publicado**. O modelo passaria a colher
potência que o array não tem.

**É o mesmo erro que já apanhaste no teu `PACKING_EFFICIENCY = 0.83`**: um fator agregado derivado
como rácio entre duas medições em condições diferentes, que continha packing, temperatura e MPPT ao
mesmo tempo. Ter o caso documentado poupou-lhe semanas.

**E falta um fator na cadeia dele: a conversão do buck.** Entre o MPPT e a bateria há um conversor
com perdas, e ainda não está medido — sai da bancada em outubro.

---

# PARTE C — A cadeia lógica

```
   ┌─ 1. MODELO ────────────────────────────────────────┐
   │  a missão fecha? o que mais pesa?                   │
   │  → défice de 1389 Wh, mas com barra de erro de      │
   │    1699 Wh entre anos                               │
   └────────────────────┬───────────────────────────────┘
                        ▼
   ┌─ 2. PLACA ─────────────────────────────────────────┐
   │  o hardware que corre o MPPT                        │
   │  → buck síncrono 48→24 V, 14 A, em produção         │
   └────────────────────┬───────────────────────────────┘
                        ▼
   ┌─ 3. CONTROLO ──────────────────────────────────────┐
   │  como se regula, e prova-se que é estável           │
   │  → margens 67 a 87°, ganho fixo, modelo fechado     │
   └────────────────────┬───────────────────────────────┘
                        ▼
   ┌─ 4. FIRMWARE ──────────────────────────────────────┐
   │  a lógica, escrita e testada no PC                  │
   │  → 126 verificações automáticas, 20 ago             │
   └────────────────────┬───────────────────────────────┘
                        ▼
   ┌─ 5. HITL ──────────────────────────────────────────┐
   │  prova que a lógica funciona e MEDE o η de tracking │
   │  → CORREU: 8 estímulos medidos, 4 defeitos          │
   │    encontrados, η assente de 99.99%. Falta o (c)    │
   └────────────────────┬───────────────────────────────┘
                        ▼
   ┌─ 6. BANCADA ───────────────────────────────────────┐
   │  prova o físico: eficiência de conversão e térmica  │
   │  → outubro                                          │
   └────────────────────┬───────────────────────────────┘
                        ▼
        os números medidos voltam ao modelo,
        e tudo vai para o RELATÓRIO e a CARTA
```

`[I]` **Repara no que mudou no bloco 5, e porque importa.** A v3 dizia "planta escrita; falta o
lançador". Agora o bloco não só está feito — **produziu resultados que alteraram os blocos 3 e 4**.
A cadeia deixou de ser um pipeline de cima para baixo e passou a ter realimentação: o HITL corrigiu
firmware, e o firmware corrigido mudou o que o controlo pode afirmar.

---

# PARTE D — Onde estás, em detalhe

## D.1 Fechado

| Item | Estado |
|---|---|
| **Modelo de energia** | corrigido, no `main`, reproduz o baseline (6171 Wh, −1389 Wh) |
| **Esquemático** | 122 componentes, 55 nets, 289 ligações, auditado |
| **Layout** | 100 × 100 mm, 4 camadas, laço de comutação de **30 mm²** |
| **Encomendas** | JLCPCB, Mouser, amostras Würth. Total €212.10 |
| **Modelo de controlo CV** | margens, crossover, assentamento, papel do notch e do damper |
| **`KI_CC`** | **9.66399**; o teste (e) do HITL correu e não o contrariou |
| **Modelo de sombreamento** | lock-up quantificado, mais o eixo da curvatura |
| **Varrimentos** | premissas, janela, ano, tilt |
| **Verificações de hardware** | envelope do indutor, condensadores, cap-check com 1.8× de folga |
| **Firmware, camada de lógica** | controlo, seguidor, supervisor, protocolo, HAL do PC |
| **Arranque a frio** | **fechado três vezes**: simulação, e duas correções que o HITL forçou |
| **Constantes de firmware** | **25 verificadas**; três acrescentadas a 15 ago |
| **Limiares térmicos** | validados; **modo de falha do NTC implementado** |
| **Planta do HITL** | escrita e verificada, **24 verificações** |
| **Lançador do HITL** | **escrito 15 ago**, em passo travado |
| **Matriz de estímulos** | **oito casos medidos**, incluindo o trip por hardware |
| **Orçamento de ciclos da ISR** | **medido: 1.22% do período** |
| **Revisão de silício** | **`0x2003`, marcação X — errata do ADC corrigida** |

## D.2 O repositório

```
uav_solar_avionics/
├── config/params.py           todas as constantes, com premissas declaradas
├── src/model/                 painel, bateria, simulação, planta do buck
├── src/utils/                 PVGIS, plotting
├── src/analysis/              cv_loop_model, sensitivity, window_sweep,
│                              tilt_sensitivity, inductor_envelope,
│                              cap_check, pdu_shading, pdu_camber,
│                              camber_factor, test_pv_curve
├── src/hitl/                  protocol, pv_source, hitl_plant,
│                              run_hitl, stimuli, e testes
├── firmware/
│   ├── include/               params.h, hal.h, control.h, mppt.h,
│   │                          supervisor.h, hitl_protocol.h
│   ├── src/                   main.c, control.c, mppt.c, supervisor.c,
│   │                          hal/hal_hitl.c
│   ├── test/                  test_control.c, test_mppt.c,
│   │                          test_supervisor.c, test_shared_constants.py
│   └── Makefile
├── bench/                     orçamento de ciclos no Nucleo, sem HAL da ST
├── tools/                     cold_start, stress, check_constants
├── docs/                      análises e registo de bring-up
└── figures/
```

**Porque é que o firmware vive no mesmo repositório.** Partilha constantes com o modelo da planta —
os ganhos integrais, os coeficientes do notch, a resistência do ramo do indutor, o período de
controlo — e partilha o protocolo das tramas do HITL. Separados em dois repositórios, esses
divergiriam **em silêncio**: o HITL continuaria a correr e a medir o conversor errado.

`[I]` **E isso não é hipotético.** O `test_shared_constants.py` recalcula dez constantes e falha se o
header discordar. **A 15 de agosto foi essa disciplina que apanhou o `check_constants.py` a mentir**
— reportava o cooldown de faltas com o valor antigo um dia depois de o header mudar, porque copiava
os valores em vez de os ler. Passou a lê-los.

## D.3 As 126 verificações, discriminadas

A v3 dizia "75 verificações automáticas" e mais nada. **Esse formato é a razão de terem aparecido
quatro erros de contagem nos guias:** um agregado não se consegue verificar sem refazer a soma toda,
portanto ninguém o verifica, portanto envelhece em silêncio.

| Ficheiro | Verificações |
|---|---|
| `test_control.c` | 11 |
| `test_mppt.c` | 12 |
| `test_supervisor.c` | 31 |
| `test_protocol.py` | 13 |
| `test_pv_source.py` | 16 |
| `test_hitl_plant.py` | 33 |
| **Subtotal** | **116** |
| `test_shared_constants.py` | 10 constantes |
| **Total** | **126** |

Os 75 antigos decompõem-se em 11 + 9 + 26 + 13 + 16 = 75, exato. As nove acrescentadas a 20 de
agosto são cinco do comparador de hardware e quatro da reconciliação de polos:
`11 + 12 + 31 + 13 + 16 + 33 = 116`.

`[F]` **E o formato provou-se outra vez.** Ao escrever esta atualização a soma foi feita de cabeça
duas vezes, dando 122 e depois 125, ambas erradas. Só refazendo a discriminação ficou 126. Um
agregado que ninguém refaz envelhece em silêncio, e a discriminação é a única defesa.

## D.4 Aberto

| Item | Bloqueia | Quando |
|---|---|---|
| Caso (c), sombreamento parcial | fecha a pergunta de missão | precisa do `pdu_shading` na planta |
| `hal_board.c` e periféricos | bring-up | setembro |
| Bring-up da placa | a bancada | setembro |
| Bancada | η de conversão e térmica | outubro |
| **Corrida conjunta de bateria** | recomendação de armazenamento | tens os números |
| `pv_source` importa `pdu_shading` sem qualificar | só corre com `PYTHONPATH` montado por fora | dez minutos |
| NTC como proxy das junções | limiares térmicos finais | só a bancada decide |

`[F]` **O trip por hardware saiu desta lista a 20 de agosto, e a fechá-lo apareceu o quarto
defeito.** O `hal_fault_clear()` estava declarado no `hal.h`, implementado vazio, e **nunca chamado
por ninguém**. Como a entrada de falha do HRTIM latcha, o `fault` continuava asserido depois do
arrefecimento independentemente de a condição ter passado, portanto o ramo de retry era sempre
verdadeiro: **qualquer falha, mesmo transitória, gastava o orçamento inteiro e acabava latched**, e
o `enter(s, SUP_STOP)` era código inalcançável em hardware. O supervisor ganhou uma fase de limpeza
antes de julgar.

`[I]` **A classe é diferente das três anteriores.** Aquelas eram de **interação** — cada função
fazia o que documentava, e o defeito estava no que faziam umas às outras. Esta é de **omissão**:
uma peça declarada, nunca ligada, e invisível aos testes unitários precisamente porque estes
passavam o `fault` como argumento e portanto nunca precisavam de quem o limpasse.

**E o caso (i) que o exercita produziu o número que vale a pena citar:** entre o comparador abrir o
andar e o supervisor saber disso passam **972 tramas, ou 97 ms**. Três ordens de grandeza entre a
camada de hardware e a de software, medidas em vez de afirmadas.

**Consequência: a política de faltas nunca corre ponta a ponta.** Só é exercitada pelos testes
unitários, que passam o `fault` como argumento — e foi exatamente aí que o `FAULT_COOLDOWN_S` esteve
errado por um fator de cinco durante semanas. **A classe de defeito já se manifestou uma vez neste
sítio exato.**

---

# PARTE E — O cronograma

## E.1 O plano e o real

| Data | Planeado | Real |
|---|---|---|
| 21 jul | fechar o esquemático | derrapou para 31 jul |
| 23 jul a 4 ago | layout | fez-se em 31 jul e 1 ago |
| **5-6 ago** | encomenda | ✔ **feita a 4 ago** |
| 7 a 14 ago | ausência | leitura: AN4539, RM0440 |
| **15 a 22 ago** | planta do HITL, periféricos se der | ✔ **HITL inteiro feito a 15** |
| 23 a 27 ago | escrita, não depuração | |
| 27 ago a 7 set | soldar, bring-up, ensaios | |
| **30 set** | **gate: controlo fechado** | o entregável central |
| out | bancada | |
| nov | relatório | |
| dez | candidaturas | o destino final |

## E.2 O gate de 27 de agosto está cumprido, doze dias antes

`[F]` **A condição era chegar a 27 de agosto com a malha CV a fechar contra o modelo.** Fecha, com
99.99% de eficiência de tracking em regime assente, e o arranque a frio é determinista.

`[I]` **Isso muda o perfil de risco do projeto.** Os onze dias de 27 de agosto a 7 de setembro
passam a ser só hardware, que era o objetivo. E os sete dias de 15 a 22 que sobraram **têm um uso
melhor do que estender o HITL**: a revisão dos guias, porque a escrita de 23 a 27 parte deles.

## E.3 O caminho crítico, atualizado

```
leitura  →  HITL  →  GUIAS  →  soldar  →  bring-up  →  bancada
(7-14)     (✔15)    (16-22)    (27 ago)     (set)       (out)
```

`[I]` **A revisão dos guias entrou no caminho crítico**, e vale explicar porquê. O calendário reserva
23 a 27 de agosto para escrita. Os guias são a matéria-prima dessa escrita, e só a 15 de agosto
invalidámos: quatro contagens, uma afirmação falsa sobre uma função que não existe, um critério de
aceitação que pressupõe um algoritmo não implementado, e a justificação do `D_MAX`.

**Escrever a tese a partir de guias com afirmações falsas é como o erro chega ao documento final** —
e é o modo de falha recorrente já identificado neste projeto. Cinco dias de escrita não dão para
escrever *e* auditar.

`[I]` **Onze dias para soldar 122 componentes e correr os ensaios continua a não ter folga.** A
soldadura é plausível em dois dias com dedicação exclusiva, mas não há margem para nada correr mal.
O gate de 30 de setembro tem folga; o de 7 não.

---

# PARTE F — O que mudou na tese

Esta parte é a mais importante deste documento.

## F.1 O que a tese dizia

> A missão não fecha. O maior fator eletrónico mensurável é o η de tracking do MPPT, com 450 a
> 900 Wh, e só o HITL o mede. Portanto a coluna de eletrónica é central.

## F.2 O que os dados mostram

**Primeiro, o orçamento de tracking estava inflado.** A escada da literatura limita a perda a 2 a 4%
com irradiância uniforme, ou seja 130 a 260 Wh, não 450 a 900.

`[F]` **E agora está medido, não estimado: 0.24% na manobra, 3.76% no bordo de nuvem.** Os dois
dentro da escada.

**Segundo, o varrimento de premissas põe o tracking em quinto lugar**, com 114 Wh.

**Terceiro, e é o achado maior: a janela e o ano dominam tudo.**

| Fator | Impacto |
|---|---|
| Janela de missão (jun a out) | **1886 Wh** |
| Ano, ao mesmo dia | **1699 Wh** |
| Carga de voo (40 a 50 W) | 1282 Wh |
| Maior incerteza de modelo (curvatura) | 239 Wh |

**Três dos cinco anos testados dão 50 a 53 W sustentáveis, acima da carga de 45 W.** O ano 2020, que
é o baseline, é um dos dois piores da amostra.

## F.3 O reenquadramento

> A viabilidade não é uma propriedade da aeronave, é uma propriedade do par janela-ano. Em meados de
> setembro a potência sustentável varia entre 37 e 53 W conforme o ano, contra uma carga de 45 W,
> portanto **o veredito muda de sinal dentro da variabilidade meteorológica normal**. Em julho a
> missão fecha com folga em todos os anos testados.
>
> As incertezas de modelo, todas abaixo de 239 Wh, são uma ordem de grandeza menores que essa
> dispersão, e entre elas nenhuma domina.
>
> E a média não chega como critério: o ano 2018 tem potência sustentável acima da carga e mesmo assim
> deixa 291 Wh por alimentar, porque a energia chega na altura errada.
>
> O maior fator que **esta coluna consegue medir** é o η de tracking. O HITL é o único instrumento
> que o mede, e a questão em aberto é se o sombreamento parcial o promove de comparável a dominante.

## F.4 Porque isto é melhor, não pior

**É verdade e é verificável.** Qualquer avaliador pode correr o `window_sweep.py` e confirmar.

**Continua a justificar a tua coluna, com um argumento mais preciso.** Não porque o conversor domine,
mas porque **é o único fator que tu controlas e o único que só tu podes quantificar**.

**Demonstra a competência que os avaliadores procuram.** Reconhecer que a premissa central não
resistia aos dados, e reenquadrar em vez de defender, é o que distingue engenharia de advocacia.

`[F]` **E a 15 de agosto ganhou uma quarta razão.** O argumento "só o HITL mede isto" era
metodológico e abstrato. Agora o HITL **encontrou três defeitos**, e isso demonstra que o instrumento
não só mede como **deteta** — o que é um argumento mais forte e mais difícil de contestar. Ver a
Parte I.

## F.5 Trabalho anterior do IST que converge, com o autor a errar a causa

A tese do **Luís Parada** (LEEUAV, IST 2016, orientação de André Marta) faz o projeto conceptual de
um UAV solar para a mesma classe de missão, com as **mesmas células SunPower C60**. E obtém:

> 7.5 h de autonomia no equinócio de março contra quase 10 h no de setembro.

**33% de variação só pela altura do ano, com o mesmo avião no mesmo local.** É a tua conclusão
central, encontrada dez anos antes no teu departamento.

**Mas a tese atribui isso ao ângulo de incidência solar, e está errada.** Pelas equações da própria
tese, o fator de excentricidade da órbita dá 1.0081 em março contra 0.9938 em setembro, e a
declinação difere 0.2°. **A geometria favorece março em 1.4%.** A causa real está na matriz de índice
de céu limpo que ele publica e não interroga: setembro é sistematicamente mais limpo.

**E há uma frase que vale mais que tudo o resto.** Sobre a convergência do projeto de energia, o
Parada escreve que, como o requisito não especifica para qual dos equinócios a autonomia deve ser
cumprida, o projeto se considera convergido **se ultrapassar as 8 horas em pelo menos um deles**. E
os números: com as duas baterias de projeto, março dá 7h34 e não cumpre.

`[F]` **Um projeto de UAV solar do IST declarou-se convergido escolhendo o equinócio favorável.** Não
é má-fé — o requisito estava mal especificado e o autor diz isso explicitamente. Mas é a demonstração
perfeita da tua reformulação: **quando a janela não é especificada, o projeto escolhe a que o faz
passar.**

## F.6 E uma segunda lacuna documentada no mesmo programa

O LEEUAV usa um **MPPT de catálogo**, o Genasun GV-10, com 140 W de saída máxima e eficiência média
medida de **88.84%** — valor que a tese descarta a favor dos 92% do fabricante.

Um programa de três instituições, com teses dedicadas a propulsão, aerodinâmica, estruturas,
autopiloto e comunicações, **encomendou a conversão de potência a um catálogo**.

`[I]` **É a lacuna que este trabalho ocupa**, e é documentada em vez de argumentada. Escala, para
contexto honesto: o LEEUAV é 3S a 11.1 V e 140 W; este é 48 → 24 V e ~275 W de pico. Duas vezes a
potência e quatro vezes a tensão — não é o mesmo problema, e não convém sugerir que é.

## F.7 O estado dos documentos

| Documento | Estado |
|---|---|
| `guia_hitl_v6.md` | ✔ **20 ago**: trip por hardware, caso (i), reconciliação de polos |
| `guia_firmware_v5.md` | ✔ **20 ago**: 126 verificações, quatro defeitos |
| `guia_controlo_v6.md` | ✔ **20 ago**: M.7, margens conservadoras |
| `guia_placa_v5.md` | ✔ **20 ago**: H.2.1, camadas de proteção medidas |
| `guia_literatura_v3.md` | ✔ **20 ago**: Saloio, Athayde, Branco, lista do Marta |
| `guia_bancada_v4.md` | ✔ **20 ago**: D.2 sem compras e sem bateria |
| `guia_estado_geral_v5.md` | ✔ este |
| `correcoes_cirurgicas_2026_08_15.md` | ✔ **novo**: sete blocos para placa, controlo, sombreamento |
| `folha_alteracoes_2026_08_15.md` | ✔ novo |
| `triagem_guias_2026_08_15.md` | ✔ novo |
| `guia_simulacoes_v3.md` | ✔ reescrito 6 ago; **confirmar, sem erros conhecidos** |
| `guia_sombreamento_v3.md` | **uma linha falsa**, correção 7 no documento cirúrgico |
| `guia_controlo_v5.md` | **duas correções**, 5 e 6 no documento cirúrgico |
| `guia_placa_v4.md` | **quatro correções**, 1 a 4 no documento cirúrgico |
| `guia_bancada_v3.md`, `guia_bateria_v2.md`, `guia_literatura_v2.md` | não revistos, sem erros conhecidos |
| `ao_voltar_14_agosto.md` | **executado por completo — arquivar** |
| `cold_start_analysis.md`, `constants_check.md` | ✔ no repositório |

`[I]` **A v3 registava o `guia_placa_v4` como "não revisto, sem erros conhecidos". Tinha um erro** —
a justificação do `D_MAX` — e só apareceu por cruzamento com outro guia, não por leitura. **A frase
"sem erros conhecidos" quer dizer "ninguém procurou".**

---

# PARTE G — Os próximos passos

## G.1 Feito a 15 de agosto

1. ✔ `hitl_plant.py`, 24 verificações
2. ✔ `run_hitl.py`, lançador em passo travado
3. ✔ Sete estímulos medidos: (a), (b), (d), (d2), (e), (f), (f2), (g)
4. ✔ **Orçamento da ISR no Nucleo: 1.22% do período**
5. ✔ Revisão de silício lida: `0x2003`
6. ✔ Três defeitos de firmware corrigidos

## G.2 De 16 a 22 de agosto: os guias

**Por esta ordem, e a razão é que cada um depende do anterior:**

1. ✔ `guia_hitl_v5` — é onde estão os números
2. ✔ `guia_firmware_v4` — acompanha nas constantes
3. ✔ Correções cirúrgicas a placa, controlo, sombreamento
4. ✔ Este documento, que é o espelho de todos
5. Aplicar as correções cirúrgicas aos ficheiros
6. Confirmar `guia_bancada`, `guia_bateria`, `guia_literatura`, `guia_simulacoes`

**Se sobrar tempo, e por esta ordem de valor:**

7. Modelar o trip por hardware no HITL — uma tarde, e fecha uma lacuna real
8. Corrida conjunta de bateria com os números do João
9. Caso (c), sombreamento parcial — caro, e é confirmação e não descoberta

## G.3 De 27 de agosto a 7 de setembro: a placa

**Montagem e bring-up, por ordem:**

1. Inspeção visual e continuidade, sobretudo polaridade dos polímeros
2. Alimentar **só a partir da bateria** com fonte limitada em corrente (o VIN é realimentado a ~23 V
   pelo díodo de corpo do Q1)
3. Verificar o PGOOD e os rails de 12 V e 3.3 V **antes de qualquer PWM**
4. Programar por SWD, confirmar heartbeat
5. Calibrar os quatro canais analógicos contra um DMM
6. **Medir o dead-time no `Vgs` do Q2**, pontos de prova 6 e 7. Nunca por cálculo
7. Só então habilitar PWM, com duty muito baixo e carga resistiva

**Duas coisas novas a resolver antes disto:**

`[F]` **A limpeza do fault do HRTIM, resolvida a 20 de agosto.** O `main.c` chama agora o
`hal_fault_clear()` quando o supervisor o pede, através de um `clear_request` novo no estado. A
limpeza é **por nível, não por flanco**, porque a entrada de falha do HRTIM também é: limpar com a
condição ainda presente volta a latchar, e é essa a realidade que a política de retry tem de
sobreviver.

**Requisito que isto cria para o `hal_board.c`:** a implementação da placa tem de limpar mesmo a
flag de falha do HRTIM. Se não limpar, o rearme não funciona na placa como funciona em HITL, e o
conversor latcha à primeira falha, mesmo transitória.

`[F]` **E a receita de ligação por SWD que funciona no Nucleo**, descoberta a 15 de agosto e que vai
poupar horas:

```
-c "reset_config srst_only srst_nogate connect_assert_srst"
-c "adapter speed 480"
-c "init; reset halt; ..."
```

O `reset_config` por omissão para este alvo é `none`, portanto o OpenOCD nunca usa o NRST. Sem isto,
um alvo a correr a 170 MHz fica inacessível e parece avariado.

## G.4 Outubro: a bancada

Mede o η de conversão e a térmica. Notas críticas:

- **Nunca ligar a bateria diretamente ao J5** com a placa desligada: o pico de carga do `Cin` pelo
  díodo de corpo do Q1 é de ~40 A, acima do limite de inrush de 30 A dos polímeros
- Fusível de 25 A em linha, e conector polarizado no chicote
- **Medir a ressonância de entrada nas duas configurações**, com e sem o damper populado. É validação
  de modelo com dois pontos e vale mais no relatório que chegar lá com ele soldado
- Calibração in-situ dos quatro canais, com coeficientes em firmware
- `[F]` **E o varrimento de duty**, que foi reclassificado do HITL para aqui: na bancada a curva P-V é
  desconhecida, e o varrimento é o único modo de a levantar. Produz de passagem a figura para o
  relatório

---

# PARTE H — Os riscos

| # | Risco | Probabilidade | Mitigação |
|---|---|---|---|
| 1 | Bring-up de periféricos em setembro | **baixa-média** (era média) | lógica escrita **e validada contra planta**; receita de SWD conhecida |
| 2 | **Onze dias para soldar e ensaiar** | média | **gate de 27 ago cumprido a 15** |
| 3 | Erro de footprint só detetável na montagem | média-baixa | verificados os seis ativos |
| 4 | Curva de aprendizagem do HRTIM | média | AN4539 lido |
| 5 | Ruído analógico degrada as margens | média | **é a única incógnita que resta no controlo** |
| 6 | O sombreamento revela-se real | baixa-média | análise geométrica aponta para não |
| **7** | **Guias com afirmações falsas na escrita** | **média** | **em curso; é o caminho crítico** |

**O risco 1 baixou outra vez.** A lógica não só está escrita, está **exercitada contra uma planta
não-linear com firmware real**, e três defeitos foram removidos antes de tocar em hardware.

**O risco 2 mantém-se como principal de calendário**, mas a mitigação foi cumprida com antecedência.

`[F]` **O risco 5 ganhou uma consequência nova.** O `P_ZERO_W` — o limiar de potência nula do seguidor,
que corrige um dos três defeitos — é derivado como dois LSB de corrente, portanto **depende do
`ADC_VREF_V`**. E o `guia_placa_v4` identifica um pico de ~18 dB de ressonância no rail que alimenta
o `VREF+`, corrigido com o C48. A margem é grande, mas a dependência existe e não existia antes.

**O risco 7 é novo e é o principal do próximo troço.** Não tem mitigação a não ser fazer a revisão
antes de 23 de agosto.

---

# PARTE I — O que o HITL encontrou

`[F]` **Um único estímulo — o arranque a frio — expôs três defeitos.** Nenhum era detetável pelas 117 de então
verificações, e a razão é a mesma nos três: **são defeitos de interação entre módulos**, e cada
módulo estava correto.

## I.1 Duty zero não é o mesmo que andar aberto

**Onde:** no lançador e na planta, não no firmware de voo.

O `hal_hitl.c` força `duty = 0` quando o andar está desligado. **Mas zero na planta significa
low-side a conduzir 100% do período**, o que põe −24 V aos terminais do indutor. Com ambos os MOSFETs
abertos não há caminho nenhum para a corrente.

Medido: a corrente correu para **−328 A**, e o η de tracking saiu negativo.

**Correção:** o estado do andar viaja na trama como `HITL_FLAG_PWM_ON`, e a planta ganhou um estado
topológico distinto.

## I.2 O defeito que teria voado

`[F]` **O `main.c` semeava a referência do seguidor com `V_REF_MAX_V`, que são 62 V.**

O `Voc` vai de 52.2 V a 60 °C até 64.3 V a −20 °C. **A semente só era atingível na ponta fria do
envelope.**

Acima do `Voc`, a malha CV baixa o duty até bater no limite inferior, onde `d·V_pv = V_bus` e a
corrente é exatamente zero. Potência nula dos dois lados de qualquer perturbação, e o P&O sem
gradiente não se move.

**Equilíbrio estável em potência zero, em qualquer dia acima de −20 °C.** Medido: um único valor de
duty em **29 001 tramas**, três segundos simulados.

**O UAV teria descolado e não colhido nada.**

**Correção:** semear com o `V_pv` medido menos um passo, que é o `Voc` verdadeiro no instante em que o
andar liga.

## I.3 O defeito sem sintoma determinista

`[F]` Depois de corrigir a semente, o bloqueio passou a durar 5131 tramas. **O que o libertava era
arredondamento.**

| Irradiância | Trama de libertação |
|---|---|
| 999 W/m² | 2727 |
| 1000 W/m² | 6054 |
| 1001 W/m² | 6054 |

**Uma variação de 0.1% muda o instante por um fator de 2.2, e duas irradiâncias diferentes libertam
na mesma trama ao dígito.** Isso não é física. É o momento em que a diferença entre duas potências
quase-nulas deixa de ser exatamente zero, decidido por bits de arredondamento.

**Na placa, com ruído de ADC em vez de arredondamento, o empate quebrar-se-ia em sentidos aleatórios
— e podia não quebrar.**

**Correção:** manter o sentido quando ambas as leituras estão abaixo de `P_ZERO_W`, derivado como dois
LSB de corrente à tensão do barramento, 0.155 W.

**Depois:** corrente na trama **1665** a 999, 1000 e 1001 W/m², a mesma ao dígito, e η assente de
**99.99%**.

## I.4 Cinco lições de método

`[I]` Estas valem para o relatório, e valem para o resto do projeto.

**1. Observar, não inferir.** A referência do seguidor foi inferida três vezes e as três estavam
erradas. O que resolveu foi pôr a grandeza na trama.

**2. Cuidado com a grelha de amostragem.** O `v_ref` oscilava com período de 200 tramas e um
amostrador de 400 em 400 mostrou uma linha reta. A partir desse artefacto construiu-se uma explicação
coerente e falsa.

**3. Um resultado nulo pode ser do teste.** O caso (d) deu −0.05 pontos e parecia dizer que a lentidão
da malha a baixa irradiância não custa nada. Custa 2.31.

**4. Uma flag de estado não é uma métrica de desempenho.** A `cc_active` diz quem detém o duty, não se
a corrente está regulada. Confundi-las deu um handoff aparente de 34.9 ms onde a regulação demorou
7.8.

**5. As contagens dos guias não são fiáveis; os números são.** Quatro erros de contagem num dia, e
**nenhum resultado numérico falhou** — a tabela de verificação da planta tem oito valores
independentes que coincidiram exatamente. A causa é sempre a mesma: contagens escritas antes de o
ficheiro estar terminado, e nunca revistas porque ninguém as consegue verificar sem refazer o
trabalho.

---

# PARTE J — Como falar disto

## J.1 Na reunião com o Athayde

Três camadas.

**O quadro geral.** A viabilidade é dominada pela janela de missão e pela meteorologia, com dispersão
de 1886 e 1699 Wh. As incertezas de modelo estão todas abaixo de 239 Wh. **Reenquadrei a tese em
conformidade**, e há trabalho anterior do IST que converge com a mesma conclusão e erra a causa.

**A engenharia.** A planta tem estados `V_pv` e `i_L`, a ressonância move-se com o duty entre 848 e
1901 Hz, e o ganho DC varia como `1/d0²`. Ganho fixo com integrador e notch, margens de 67 a 87° em
todo o envelope. **A camada de lógica tem 126 verificações automáticas, e o orçamento da interrupção
está medido no Nucleo: 1.22% do período, com 207 ciclos de pior caso em 17 000 disponíveis.**

`[F]` **E a planta do HITL está reconciliada com o modelo de controlo desde 20 de agosto.**
Linearizada numericamente, dá 1082 Hz contra os 1069 previstos e amortecimento de 0.1866 contra
0.1881. A reconciliação produziu um resultado: **o modelo de controlo subestima o amortecimento
por um fator de 1.7, do lado seguro**, porque assume o barramento rígido e à ressonância LC ele não
é — `1/(ω·C_out)` vale 0.32 Ω contra `r_batt` de 0.05, portanto o ramo do indutor carrega
`R_L + r_batt`. **As margens de 67 a 87° são conservadoras.**

**A validação, e é aqui que a conversa mudou.** O HITL correu e mediu a eficiência de tracking:
99.99% assente, 99.76% em manobra, 96.24% em bordo de nuvem. **E encontrou quatro defeitos que os testes unitários não viam**, um deles um equilíbrio estável em
potência zero que teria impedido o arranque em qualquer dia acima de −20 °C, e o quarto uma peça
declarada e nunca ligada que fazia qualquer falha transitória acabar latched.

**As duas classes são diferentes e vale a pena separá-las no relatório.** Os três primeiros são de
interação: cada função fazia o que documentava, e o defeito estava no que faziam umas às outras. O
quarto é de omissão, e era estruturalmente invisível aos testes unitários porque estes forneciam
eles próprios o argumento que a peça em falta devia limpar.

Declara os limites: **é SIL com firmware real, não HIL completo**, e o HITL não diz nada sobre timing
— isso mediu-se à parte, na placa.

**Leva as decisões como decisões** (revisão por exceção), e os pedidos genuínos: olhos frescos nas
premissas, e a discrepância de barramento entre o `guia_placa` e a medição do pico de corrente.

## J.2 No relatório

A estrutura: **pergunta → modelo → descoberta → construção → validação → fecho honesto.**

O que distingue um relatório forte:

- **a secção de limites**, com as premissas não mensuráveis declaradas
- **o registo de decisões** com justificação, que mostra o processo
- **a secção que conta o reenquadramento**: a premissa inicial, os dados que a contrariaram, e a
  conclusão revista
- **a comparação com o precedente local**, que é concreta: o LEEUAV comprou o MPPT, e a tese do TSB
  não conseguiu comparar algoritmos por ter ensaiado ao ar livre
- `[F]` **e agora a secção dos defeitos encontrados**, que é a mais forte de todas, porque mostra o
  instrumento a funcionar em vez de o argumentar

## J.3 Nas candidaturas

O que a EPFL e a ETH querem ver é que fazes engenharia autónoma e rigorosa. A tua história tem os
ingredientes:

- **apanhaste os teus próprios erros**: o fator de packing, o `R_L` incompleto, o INA240 a saturar
  abaixo do trip, o LED que não podia acender, um `ETA_MISMATCH_WIRING` duplicado, um critério de
  persistência que declarava não-viável o melhor ano da amostra, a margem do `d_min` que comandava
  20 A, um cooldown de faltas que era um único tique, e uma ferramenta de auditoria que mentia
- **construíste um instrumento que encontrou defeitos que os testes não viam**, incluindo um
  comportamento não reproduzível que dependia de arredondamento
- **tomaste decisões justificadas com números**, e mudaste de ideias quando os números mudaram
- **e reenquadraste a tese quando os dados contrariaram a premissa central**

E há um artefacto de software a mostrar: um repositório onde o modelo em Python e o firmware em C
partilham constantes verificadas por teste, com a camada de controlo testável sem hardware, e um
banco de ensaio que fecha a malha entre firmware real e uma planta não-linear.

---

## Se só memorizares seis coisas

1. **O produto é a evidência, não o avião.** Relatório e carta.
2. **O gate de 27 de agosto está cumprido doze dias antes.** A malha CV fecha contra o modelo com
   99.99% de eficiência de tracking em regime assente.
3. **A tese mudou:** a viabilidade é dominada pela janela e pela meteorologia, não pelo conversor. A
   tua coluna continua central por ser a única mensurável, e isso é um argumento melhor.
4. **O HITL não só mediu, encontrou.** Três defeitos num só estímulo, um deles um equilíbrio estável
   em potência zero que teria impedido o arranque em qualquer dia acima de −20 °C.
5. **O caminho crítico é agora a revisão dos guias**, porque a escrita de 23 a 27 de agosto parte
   deles e há afirmações falsas por corrigir.
6. **O acoplamento massa-potência é calculável e contraria a recomendação óbvia:** +143 Wh de bateria
   custam +438 Wh de consumo em sete dias. Mas capacidade e energia não são a mesma moeda, e só o teu
   modelo decide.
