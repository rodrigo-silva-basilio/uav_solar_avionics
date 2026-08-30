# O HITL do PDU v1 — guia completo, do zero

**Versão:** 5, 15 de agosto de 2026. Substitui a v4 de 7 de agosto.

**Novo na v5, de 15 de agosto:** o lançador está escrito, sete estímulos foram medidos, e o η de
tracking deixou de ser previsão e passou a número. Pelo caminho o HITL encontrou três defeitos que
nenhum dos 117 testes automáticos de então via, e um deles teria feito o UAV descolar sem colher
nada.

**Novo na v6, de 20 de agosto.** O **trip por hardware corre ponta a ponta** — caso (i), oitavo
estímulo — e ao ligá-lo apareceu **o quarto defeito**, de uma classe diferente dos três primeiros.
A planta foi **reconciliada com o modelo de controlo**, o que fechou dívida documentada desde 6 de
agosto e produziu um resultado: **as margens de fase são conservadoras por um fator de 1.7**. São
126 verificações.

**Estado:** o firmware está escrito e verificado, a planta está escrita e verificada, **o lançador
está escrito**, e a malha CV fecha contra o modelo com **99.99% de eficiência de tracking em regime
assente**. Falta o caso (c), sombreamento parcial.

Este documento explica **o que é o HITL, porque existe, como funciona por dentro, que testes correu,
o que cada um provou, e o que ainda não sabe**. Não assume conhecimento de teste de sistemas
embebidos.

---

## Índice

| Parte | Assunto |
|---|---|
| **A** | O problema que o HITL resolve |
| **B** | As quatro formas de testar, e onde te encaixas |
| **C** | A arquitetura, bloco a bloco |
| **D** | Um ciclo, passo a passo, e o modelo da planta |
| **E** | A matriz de estímulos |
| **F** | O teste que dá o entregável: o η de tracking |
| **G** | O que o HITL não testa |
| **H** | Os resultados medidos |
| **I** | O plano de execução |
| **J** | **O que o HITL encontrou, e o que isso ensina** |

---

# PARTE A — O problema que o HITL resolve

## A.1 O dilema

Vais escrever firmware que comanda um conversor de 48 V e 14 A. Se o firmware tiver um erro, o
hardware pode destruir-se: shoot-through nos MOSFETs, indutor a saturar, bateria a ser
sobrecarregada.

Mas para testar o firmware precisas de o correr. E para o correr precisas do hardware.

**Círculo vicioso**, e é caro de resolver por tentativa e erro: cada erro custa componentes,
tempo, e potencialmente a placa inteira.

## A.2 A ideia central

**Separar o firmware do mundo físico, e substituir o mundo físico por um modelo.**

O firmware corre como código real, e pensa que está a ler sensores e a escrever PWM. Na verdade os
números que lê vêm de uma simulação, e os que escreve vão para essa simulação.

```
        realidade                              HITL
   ┌──────────────────┐                ┌──────────────────┐
   │    firmware      │                │    firmware      │
   │       ↕          │                │       ↕          │
   │   ADC / PWM      │                │   ADC / PWM      │
   │       ↕          │                │       ↕          │
   │  placa física    │                │  MODELO em PC    │
   │  48 V, 14 A      │                │  (zero risco)    │
   └──────────────────┘                └──────────────────┘
```

**O firmware não sabe a diferença.** Essa é toda a arte.

## A.3 Uma analogia

É um simulador de voo. O piloto é real, os comandos são reais, os instrumentos mostram números
reais. Só o avião é que é matemática.

Serve para treinar procedimentos e detetar erros de decisão sem partir aviões. Não serve para
descobrir que o motor tem uma folga na chumaceira, porque isso não está no modelo.

**O HITL tem exatamente a mesma virtude e a mesma limitação.**

`[F]` **E a virtude confirmou-se de forma mais forte do que o previsto.** Um único estímulo — o
arranque a frio — expôs três defeitos, um dos quais tornava o arranque não reproduzível. Ver a
Parte J.

---

# PARTE B — As quatro formas de testar

A literatura distingue quatro níveis, por ordem crescente de realismo.

## B.1 MIL — Model in the Loop

O algoritmo de controlo é um modelo (Simulink, Python) e a planta também. **Nada é código real.**
Serve para validar a ideia de controlo antes de escrever uma linha de firmware.

## B.2 SIL — Software in the Loop

O algoritmo já é **código real**, mas compilado para o PC. A planta continua a ser modelo. Valida
a lógica do código, não o comportamento no alvo.

## B.3 PIL — Processor in the Loop

O código real corre no **processador alvo**. A planta continua a ser modelo. Acrescenta ao SIL a
verificação de que o código cabe, compila e corre no micro certo, com a sua aritmética e os seus
tipos.

## B.4 HIL — Hardware in the Loop

O código real corre no alvo **e a planta é emulada em hardware**, tipicamente com um simulador de
potência a gerar tensões e correntes reais. É o nível industrial, e custa dezenas de milhares.

## B.5 Onde te encaixas, e a honestidade que isso exige

**O teu setup é SIL com firmware real.** O firmware é o código de produção, compilado sem
alterações na lógica, mas corre no PC como processo normal; a planta é um modelo em Python, e as
duas pontas falam por `stdin` e `stdout`.

`[F]` **A v4 dizia PIL, e isso está corrigido.** PIL exige que o código corra no processador alvo.
O que corre no alvo é outra coisa: o **orçamento de ciclos**, medido no Nucleo com o contador do
DWT, e isso é um ensaio à parte com resultado próprio (ver G.3).

**A distinção interessa porque separa o que cada ensaio prova.** O SIL prova que a lógica está
certa; a medição no alvo prova que cabe no tempo. Juntar os dois num nome só perderia essa
separação.

`[I]` **Esta declaração é um ponto forte, não uma fraqueza.** Um relatório que chama HIL a um SIL
perde credibilidade quando alguém pergunta. Um que classifica corretamente e explica porque o
nível escolhido é adequado demonstra que conhece a taxonomia.

**E há precedente publicado, local e revisto por pares.** Saloio et al. 2023 (*Vehicles*
5(4):1863–1877, DEEC/IT e CIAFA) substitui as células fotovoltaicas por uma fonte DC programada com
perfis de irradiância — a média de agosto, a do pior mês e a do período — precisamente porque as
condições ao ar livre não são repetíveis, e obtém desse modo autonomias comparáveis entre cenários:
6 h, 1 h 05 e 7 h 34. Martinez-Lopez et al. 2022 (*Energies* 15(20):7562) faz o mesmo ao nível do
algoritmo, isolando o seguidor com conversor ideal e irradiância uniforme.

**Este trabalho leva a mesma ideia um nível mais fundo:** em vez de uma fonte programada, substitui
o painel por um **modelo não-linear em malha fechada**, o que permite injetar transitórios que uma
fonte programada não reproduz e conhecer o máximo verdadeiro a cada instante.

No mesmo grupo, Athayde, Moutinho & Azinheira validam a estabilização de um tail-sitter em
hardware-in-the-loop (*Robotics* 2024, **13(3):51**) e, num segundo artigo, em HITL seguido de
ensaios de voo (*Actuators* 2024, **13(6):225**). A progressão simulação → HITL → experimental está
estabelecida localmente e com revisão por pares.

`[F]` **E o deles é um nível acima do deste trabalho, o que tem de ser dito.** No artigo da
*Robotics*, os estimadores e controladores *"were then implemented in a microcontroller and
validated in a Hardware-in-the-Loop scenario"* — o código corre no alvo. Aqui corre firmware real
**num PC**, e é SIL, como a B.5 declara. Citar o precedente sem referir a diferença seria desonesto,
e um avaliador que conheça o trabalho do mentor nota. **A troca é explícita:** um nível abaixo na
taxonomia, em troca de um modelo de planta não-linear em malha fechada que uma fonte programada não
reproduz.

E Novoa Rodríguez (2021, secção 6.2) documenta o custo de não o fazer: ensaiou três algoritmos ao
ar livre em dias diferentes e conclui explicitamente que não foi possível uma comparação válida
entre eles.

`[I]` **A ordem importa.** O Saloio é uma demonstração positiva de que a substituição funciona; o
Novoa é uma admissão de falha. *"Esta metodologia já foi validada localmente e com revisão por
pares"* é argumento mais forte do que *"outro autor não conseguiu"*.

---

# PARTE C — A arquitetura

```
         PC (Python)                          firmware, processo no PC
   ┌────────────────────────┐              ┌──────────────────────────┐
   │  MODELO DA PLANTA      │              │  FIRMWARE REAL           │
   │                        │              │                          │
   │  • curva I-V do painel │ ─ medições ─►│  • lê "ADC" (do stdin)   │
   │  • indutor + bateria   │   (stdin)    │  • malha CV + notch      │
   │  • integra as EDOs     │              │  • malha CC              │
   │  • injeta perturbações │◄── duty, ────│  • seletor de mínimo     │
   │  • regista tudo        │  v_ref, ...  │  • P&O                   │
   └────────────────────────┘   (stdout)   │  • escreve "PWM"(stdout) │
                                           └──────────────────────────┘
```

## C.1 O lado do PC: o modelo da planta

Um programa Python, `src/hitl/hitl_plant.py`, que integra três equações diferenciais. Em ciclo faz
três coisas:

1. recebe um `duty` e o estado do andar
2. avança a simulação um passo
3. devolve as novas medições, como os sensores as reportariam

**Tem de ter a curva não-linear do painel**, senão o MPPT não tem máximo real para encontrar. E
tem de conseguir **injetar perturbações**: mudar a irradiância a meio para simular uma nuvem, ou
baixar a tensão da bateria para exercitar o limite de corrente.

## C.2 O lado do firmware

O código de produção, compilado com `gcc` para o PC. A HAL do HITL substitui os periféricos; tudo
acima dela é idêntico ao que vai voar.

## C.3 A camada que faz a magia: a HAL abstraída

Este é o truque de engenharia que torna tudo possível, e vale a pena perceber bem.

No firmware, as leituras de sensores **não se fazem diretamente**. Em vez de o código de controlo
chamar "lê o ADC1 canal 3", chama "dá-me a tensão do painel", e uma função por baixo decide de
onde vem esse valor:

```c
/* interface, igual nos dois modos */
typedef struct {
    float v_pv, i_pv, v_bus, i_out, t_ind;
} hal_meas_t;

void hal_read_all(hal_meas_t *m);
void hal_write_duty(float d);
void hal_wait_tick(void);
```

**Uma leitura, não cinco acessos.** Um acesso por grandeza convidaria a lê-las em instantes
diferentes, e a lei de controlo divide-as e compara-as entre si — misturar instantes invalidaria a
comparação. Na placa a conversão é disparada pelo temporizador a meio do tempo de condução, porque
o ripple é de 2.55 A pico a pico e não há filtro; amostrar noutro sítio põe ~9% de erro aleatório
em toda a leitura de corrente.

**O código de controlo é idêntico nos dois casos.** A malha, o notch, o P&O, o seletor de mínimo:
tudo igual. Só a implementação da HAL muda.

`[I]` É isto que garante que estás a testar o firmware real, não uma versão de teste. Escreves a
lógica uma vez, ela corre contra o modelo em agosto e contra o hardware em outubro sem tocar.

## C.4 O passo travado, que é a decisão de arquitetura central

**As duas pontas correm em passo travado.** O `hal_wait_tick()` bloqueia num temporizador na placa
e **à espera de uma trama** no HITL. O modelo avança um passo e envia, o firmware responde, o
modelo avança outro. **Não há relógio de parede envolvido em lado nenhum.**

`[F]` **Uma corrida a 115200 baud produz exatamente os mesmos números que uma a 2 Mbaud.** Só
demora mais. A taxa da ligação deixa de ser um requisito de fidelidade e passa a ser só uma
questão de paciência.

O erro comum é tentar tempo real: a 10 kHz de cadência de controlo isso exigiria umas 2.4 Mbaud
sustentadas nos dois sentidos, falharia, e concluir-se-ia que o método não presta.

### C.4.1 O custo, e é preciso saber dele

**Sem relógio de parede, segundos simulados custam tramas.**

O supervisor corre a 10 Hz contra um período de controlo de 100 µs, portanto **atua uma vez em cada
mil tramas**. Os 5 s de deteção de painel ausente levam **cinquenta mil**. O seguidor atua uma vez
em cada cem.

`[F]` **Qualquer estímulo que exercite a máquina de estados tem de ser dimensionado em tramas, não
em segundos.** Isto foi descoberto da pior maneira: os primeiros testes do protocolo enviavam 400
tramas, que é menos de um intervalo do supervisor, e portanto o conversor nunca arrancou — e o teste
de deteção de escuridão passou por nunca ter havido nada a parar.

### C.4.2 E o lançador não é o `test_protocol` com um ciclo à volta

`[F]` **A v4 previa que fosse, e estava errada.** O `test_protocol.py` envia todas as tramas de uma
vez e lê as respostas no fim, o que só é válido quando o estímulo **não depende da resposta**. No
HITL fechado depende: o duty que volta determina a medição seguinte.

Isso obriga a `Popen` com escrita e leitura alternadas, e traz um modo de falha próprio: se as duas
pontas esperarem uma pela outra, bloqueia para sempre. Daí que no `run_hitl.py` cada escrita seja
seguida de `flush()`, cada leitura peça exatamente `TX_SIZE` bytes num ciclo, e uma leitura vazia
seja tratada como **o firmware ter morrido** e não como leitura curta.

E o `stderr` do firmware vai para ficheiro, não para um `pipe`: um `pipe` que ninguém esvazia enche
e bloqueia o escritor tão certamente como um `flush()` em falta.

## C.5 O protocolo, e porque é binário

```
Modelo → firmware (26 bytes)        Firmware → modelo (22 bytes)
┌──────────────────────┐            ┌──────────────────────┐
│ magic   uint16 0x5A5A│            │ magic   uint16 0xA5A5│
│ seq     uint16       │            │ seq     uint16       │
│ v_pv    float32      │            │ duty    float32      │
│ i_pv    float32      │            │ v_ref   float32      │
│ v_bus   float32      │            │ i_limit float32      │
│ i_out   float32      │            │ phase   uint8        │
│ t_ind   float32      │            │ flags   uint8        │
│ crc     uint16       │            │ isr_cyc uint16       │
└──────────────────────┘            │ crc     uint16       │
                                    └──────────────────────┘
```

**Binário, não texto.** Serializar floats por decimal introduz arredondamento que se parece
exatamente com um erro de controlo, e caçar um desses custa mais do que o formato alguma vez
poupa.

**O `seq`** apanha dessincronização. Sem ele, as duas pontas saírem de passo manifesta-se como "o
controlo está estranho" e perde-se um dia a procurar no sítio errado.

**O `crc`** apanha erros de enquadramento. Uma trama com checksum errado é **saltada, não
respondida** — responder poria no registo um número de sequência que nunca chegou.

### C.5.1 As flags, e porque cada uma existe

| Bit | Flag | Existe porque |
|---|---|---|
| 0 | `cc_active` | diz **qual malha detém o duty**; ver o aviso em C.5.3 |
| 1 | `fault` | fase do supervisor |
| 2 | `latched` | orçamento de tentativas esgotado |
| 3 | `at_d_min` | num arranque a frio o duty cola-se ao limite inferior durante milhares de ciclos, e **sem a flag um traço de duty constante não se distingue de uma malha satisfeita** |
| 4 | `at_d_max` | idem, no limite superior |
| 5 | `t_sensor_bad` | **acrescentada a 15 ago**: sem ela, um sensor partido é invisível do lado do PC — o registo mostra o conversor a correr com limite nominal e nada a dizer que a proteção térmica não está a vigiar |
| 6 | `pwm_on` | **acrescentada a 15 ago**: ver C.5.2, é a correção do primeiro defeito |

### C.5.2 Duty zero não é o mesmo que andar aberto

`[F]` **Este foi o primeiro defeito que o HITL encontrou, e estava no lançador.**

O `hal_hitl.c` força `duty = 0` quando o andar está desligado, com o comentário correto de que o
modelo não deve integrar potência que nunca fluiu. **Mas zero na planta significa low-side a
conduzir 100% do período**, o que põe −24 V aos terminais do indutor. Com ambos os MOSFETs abertos
não há caminho nenhum para a corrente.

Consequência medida: a corrente correu para **−328 A** nas mil tramas antes de o supervisor
arrancar, e o η de tracking saiu **negativo**.

**A correção é o bit 6.** O `supervisor_wants_pwm()` viaja na trama, e a planta ganhou um estado
topológico distinto: com o andar aberto, a corrente do indutor decai pelo díodo de corpo do
low-side e é bloqueada abaixo de zero, enquanto o array carrega o `C_in` até ao circuito aberto.

`[I]` **Porque é que é o único sítio onde o díodo de corpo é representado:** aqui o estado do andar
chega pelo fio, em vez de ser inferido do sinal de uma corrente. Foi a inferência que fez a
tentativa anterior falhar (ver D.1.5).

### C.5.3 O `v_ref` e o `i_limit` viajam, e a razão é uma lição

`[F]` **Ambos são entradas do `control_step` que o modelo não via.** Toda a leitura de uma corrida
inferia a referência a partir da tensão a que a planta assentava.

**Essa inferência falhou três vezes num só dia.** A terceira é a mais instrutiva: a referência
estava a oscilar entre dois pontos com período de 200 tramas, e um amostrador de 400 em 400 bateu
sempre na mesma fase e mostrou uma linha reta. A partir desse artefacto construiu-se uma explicação
coerente e falsa.

`[I]` **A lição é geral: observar, não inferir.** É a mesma que o `constants_check.md` regista sobre
constantes, aplicada a sinais. Uma grandeza de que as conclusões dependem tem de estar no registo,
não ser reconstruída a partir de outras.

---

# PARTE D — Um ciclo, passo a passo

Em câmara lenta, para fixar o conceito:

**1.** O modelo tem o estado atual: `V_pv = 47.0 V`, `i_L = 6.0 A`. Envia.

**2.** O firmware recebe pela HAL abstraída. Pensa que leu os seus ADCs.

**3.** Calcula a potência: `P = V_pv × i_pv`. Compara com o ciclo anterior.

**4.** O P&O decide: "a potência subiu e eu tinha baixado a referência, portanto continuo" →
`V_pv* = 46.75 V`.

**5.** A malha CV compara 46.75 com 47.0, passa o erro pelo integrador e pelo notch, e produz
`d_CV = 0.508`.

**6.** A malha CC também calculou um candidato, digamos `d_CC = 0.62`. O seletor aplica o menor:
`d = 0.508`. A malha CV está no comando.

**7.** O firmware escreve o PWM, e a HAL em modo HITL envia `0.508`, mais `v_ref`, `i_limit`, a fase
e as flags.

**8.** O modelo recebe, integra as equações com esse duty e com `pwm_on`, e obtém `V_pv = 46.9 V`,
`i_L = 6.1 A`.

**9.** Volta ao passo 1.

Repetindo milhares de vezes, vês o sistema convergir para o MPP, reagir a uma nuvem, ou bater no
limite de corrente. **Tudo em software, tudo observável, tudo repetível.**

---

# PARTE D.1 — O modelo da planta

`[F]` **Escrito a 7 de agosto de 2026**, em `src/hitl/hitl_plant.py`, **com 24 verificações**.

## D.1.1 Os três estados

```
  di_L/dt   = (d·v_pv − v_bus − R_L·i_L) / L
  dv_pv/dt  = (i_array(v_pv) − d·i_L) / C_in
  dv_bus/dt = (i_L − i_load(v_bus)) / C_out
```

**O `v_pv` é estado, e é isso que distingue este modelo do `buck_plant.py` que já existia.** Esse
tem o `Vin` como parâmetro constante, deliberadamente, para estudar a resposta ao degrau em malha
aberta. **Sem `v_pv` como estado não há curva P-V, e sem curva P-V não há máximo para o seguidor
encontrar** — que é o objetivo do exercício inteiro.

Integração RK4 a passo fixo, dez subpassos por período de controlo.

**Com o andar aberto o sistema é outro:** a corrente decai pelo díodo de corpo do low-side e é
bloqueada em zero, o `C_in` carrega até ao circuito aberto, e o barramento só vê a carga. Ver C.5.2.

## D.1.2 Porque é um modelo médio, e porque isso está certo

O ripple de comutação não é representado. **É correto aqui**, porque o firmware amostra de forma
síncrona a meio do tempo de condução e portanto vê a média por construção.

O que o modelo não captura é o **efeito do ripple nos sensores**, e isso mede-se na bancada.

## D.1.3 O que foi verificado

| Verificação | Resultado |
|---|---|
| Balanço do indutor, `d·v_pv = v_bus + R_L·i_L` | resíduo de **4e-15 V** |
| Balanço do nó de entrada, `i_array = d·i_L` | resíduo de **5e-14 A** |
| Balanço do nó de saída | resíduo de **4e-14 A** |
| Conservação de potência | 282.129 contra 282.129 W |
| **Atinge o pico do array** a 1000, 400 e 100 W/m² | **283.92 de 283.92 W** |
| Convergência da integração, 2 contra 40 subpassos | idêntico a 1e-13 |
| Subida térmica a 19.3 A | 49.97 K contra 50 do datasheet |
| Lei do quadrado a 14 A | 26.29 contra 26.31 K |
| Cegueira do sensor à corrente inversa | −72.40 A reportados como zero |
| Condições degeneradas | `v_bus/d` a três duties |
| **Comparador de hardware**, 20 ago | dispara, abre o andar, re-latcha com a condição presente |
| **Polos contra o `cv_loop_model`**, 20 ago | **1082.4 contra 1068.6 Hz; ζ 0.1866 contra 0.1881** |

**A verificação do pico é a que mais importa:** confirma que a planta apresenta o mesmo máximo que
o modelo do array diz existir. Se discordassem, o seguidor seria pontuado contra um pico que a
planta não consegue mostrar.

### D.1.3.1 A reconciliação de polos, e quem verifica o instrumento

O argumento desta coluna é que o HITL encontrou defeitos que os testes unitários não viam. A
pergunta seguinte é **quem verifica o instrumento** — sobretudo porque o primeiro dos defeitos era
do próprio modelo da planta, e a primeira tentativa de o corrigir levou o `v_pv` a 441 V.

As dez verificações acima, até 15 de agosto, comparavam a planta **consigo própria**: álgebra
tirada das mesmas três equações que ela integra. A décima primeira compara-a com uma **descrição
independente do mesmo conversor**, o `src/analysis/cv_loop_model.py`, escrito para outro fim e
nunca reconciliado com ela. Duas descrições de um circuito que ninguém cruza são dívida
documentada; isto paga-a.

**Como.** Linearizar a planta por diferenças finitas centradas no ponto de operação, extrair os
valores próprios do passo discreto, converter para contínuo por `ln(λ)/T`. A planta tem três
estados; o modelo de controlo tem dois, porque assume o barramento rígido. **A verificação é
portanto dupla:** dois dos três polos têm de ser o par LC previsto, e o terceiro tem de estar
afastado o suficiente para que a premissa fosse justa.

`[F]` **E produziu um resultado que não estava em lado nenhum.** Com o barramento tratado como
rígido, o modelo de controlo prevê `ζ = 0.1102` e a planta dá **0.1866** — parecia 70% demasiado
amortecida. **O barramento não é rígido à ressonância LC:** `1/(ω·C_out)` vale 0.32 Ω contra
`r_batt` de 0.05, portanto a resistência da bateria domina o nó e o ramo do indutor carrega
`R_L + r_batt = 73.1 mΩ`, não os 23.1. São 3.2× mais amortecimento resistivo.

Com o termo aumentado, a mesma fórmula dá `ζ = 0.1881` contra os 0.1866 medidos, **0.8% de
desvio**. E a condutância incremental do array sai a **0.1235 S** por diferenças finitas, contra os
0.12 S que o guia de controlo tabela para o MPP — terceira concordância independente.

**Consequência: as margens de fase de 67 a 87° foram calculadas contra um conversor menos
amortecido do que o real. São conservadoras.** Não muda nenhuma decisão de projeto; muda o que se
pode afirmar sobre elas.

**Ressalva:** o polo do barramento está a 6599 Hz, **6.1× acima** do par LC. É separação suficiente
para ter chamado rígido ao barramento, mas não são as ordens de grandeza que a expressão sugere, e
é precisamente por isso que o amortecimento não bateu à primeira.

## D.1.4 A cegueira dos sensores está modelada, e tem de estar

```python
return (self.v_pv,
        max(self.array.current(self.v_pv), 0.0),
        self.v_bus,
        max(self.i_l, 0.0),          # o shunt tem referência à massa
        self.t_ind_c)
```

`[F]` Verificado: com o duty abaixo do limite, a corrente inverte a **−72 A e o sensor reporta
zero**.

**Não é conveniência de modelação, é uma propriedade da placa** — e é a razão de o limite inferior
de duty existir. Um modelo que reportasse corrente negativa deixaria esse limite por exercitar.

`[I]` **Consequência para quem lê os registos:** o `run_hitl.py` regista **duas colunas de
corrente**, a verdadeira do estado da planta e a que passa pelo modelo do sensor. Onde divergem, o
conversor saiu da região onde a planta é válida — e um registo só com o valor do sensor mostraria
isso como um zero benigno.

## D.1.5 O que o modelo não faz, e é preciso saber

**Não tem os díodos de corpo enquanto comuta.** Dentro da região onde o firmware opera nunca
conduzem, porque o limite inferior segura o duty no ponto de corrente nula.

Fora dela o modelo não é válido: reporta correntes inversas de centenas de amperes onde a placa real
clampa dentro de um volt. Uma tentativa de acrescentar o díodo por inferência do sinal da corrente
bombeou carga para o condensador de entrada sem oposição e **o `v_pv` correu para 441 V**.

`[F]` **A exceção é o andar aberto**, tratado desde 15 de agosto (C.5.2), e é tratável precisamente
porque **não** é inferido: o estado do andar chega pelo fio.

**O comparador é avaliado por subpasso, não continuamente.** A cada 10 µs, onde a placa responde em
menos de 1 µs. No caso (i), a 1.8×10⁵ A/s, isso deixa a corrente subir até **23.29 A** antes de o
modelo reagir, contra os ~22.2 A que a placa veria. `[F]` **O modelo sobrestima o pico de corrente
numa falha em cerca de 1.3 A.** O erro é conservador — o Q2 real vê menos do que o modelo diz — mas
é discretização, não física, e qualquer pico em falha citado a partir do HITL tem de vir com esta
ressalva. Fecha-se subindo os subpassos, o que o `run()` ainda não expõe.

**A carga de aviónica não está no barramento, e não precisa de estar.** A planta modela a bateria,
`i = (v_bus − v_batt)/r_batt`, e não os 45 W da aviónica. Foi considerado e **rejeitado com
números**: 45 W no barramento movem-no 92 mV, deslocam o `d_min` dinâmico 0.19 pontos percentuais,
e a condutância incremental de uma carga de potência constante vale **−0.075 S contra 20 S da
bateria**. `[F]` A bateria domina o nó por um fator de 260, e o `i_L` não muda de todo — a carga só
altera a repartição a jusante do indutor. Acrescentá-la seria um parâmetro que não mexe em nada, e
isso é pior do que não a ter: dá aparência de cobertura sem cobertura.

---

# PARTE E — A matriz de estímulos

**Nove estímulos**, dos quais **sete estão medidos**. Os três primeiros validam comportamento
nominal, os restantes são critérios de aceitação explícitos.

| # | Estímulo | O que valida | Estado |
|---|---|---|---|
| **a** | Manobra a 30°/s (0.26% de irradiância por 10 ms) | o P&O segue sem se perder | **medido** |
| **b** | Bordo de nuvem (5% por 10 ms) | o P&O aguenta a taxa mais dura | **medido** |
| **c** | Sombreamento parcial da string | o P&O prende-se num máximo local? | **medido, e prende; resolvido por varrimento global** |
| **d** | Baixa irradiância (MPP a 35 a 38 V) | o tracking degrada onde a malha assenta em 20.8 ms? | **medido, e a formulação estava errada** |
| **d2** | **A mesma, sob a taxa do bordo de nuvem** | idem, com estímulo suficiente | **medido** |
| **e** | Arranque a frio a partir de Voc | não estagna | **medido, encontrou dois defeitos** |
| **f** | Degrau que leve a corrente a 14 A | limita sem chatter | **medido** |
| **f2** | **O mesmo por rampa física** | separa o conversor do degrau | **medido** |
| **g** | Libertação do limite de corrente | sem sobredisparo de windup | **medido** |

## E.0 O varrimento de duty foi reclassificado

`[F]` **A v4 tinha um estímulo (h), varrimento de duty após cada convergência, e afirmava que o
firmware já tinha o gancho: um comando pelo protocolo e a função `mppt_global_sweep()` declarada
com corpo vazio.**

**As duas afirmações são falsas.** Não existe `mppt_global_sweep()` no firmware, nem comando de
varrimento no protocolo. A mesma afirmação estava também no `guia_sombreamento_v3` — propagou-se de
um documento para o outro sem nunca ter sido verdadeira.

**E o argumento também não se aplica ao HITL.** A v4 dizia que sem varrimento *"uma convergência
para um máximo local é indistinguível de sucesso"*. Aqui é distinguível: o `array.maximum_power()`
varre a curva verdadeira do modelo, e o `run_hitl.py` **já regista a razão entre a potência colhida
e esse máximo em cada trama**. A distinção está nos dados.

`[I]` **O varrimento por duty é indispensável na bancada**, onde a curva é desconhecida e o único
modo de saber o máximo verdadeiro é levantá-lo. É lá que pertence, e o `guia_bancada_v4` é o sítio.
Produz de passagem a figura da curva P-V para o relatório.

### E.0.1 E não deve ser escrito como algoritmo de seguimento — ainda

A adenda de curvatura mudou o enquadramento desta questão, e vale a pena fixar a decisão antes que
ela se reabra sozinha.

`[F]` **O bypass dispara abaixo de ~20° de elevação solar.** A avaliação preliminar dizia que nunca
dispararia; estava errada, porque a dispersão de inclinação ao longo da corda é de 16.5° e deixa de
ser pequena face à elevação. **Bypass a conduzir significa múltiplos picos na curva P-V**, que é
exatamente a condição em que um trepa-colinas local pode prender-se no pico errado.

**E o firmware corre P&O simples.** Não há busca global, não há re-ancoragem.

**Ordem de grandeza do risco:**

| | |
|---|---|
| Energia com o sol abaixo de 20°, dia equinocial a 40°N | **10.6% do dia** |
| Se o P&O perdesse 30% dessa fatia | 3.2% da colheita |
| Sobre 6171 Wh | **~196 Wh** |

Comparável aos 239 Wh da maior incerteza de modelo declarada. **Não é decisivo, e é a única premissa
grande que continua não testada em vez de estimada.**

**Mesmo assim, não escrever a busca global agora.** Três razões, por ordem:

1. **Não se corrige um modo de falha que não se mediu.** O caso (c) nunca correu. Sabe-se que a
   *condição* para múltiplos picos existe; não se sabe se o P&O prende. Escrever código de controlo
   com base numa hipótese é o padrão que este projeto critica noutros.
2. **O custo em energia não é o argumento, e convém dizê-lo para não ser usado erradamente.** Um
   varrimento de `V_REF_MIN` a `V_REF_MAX` a 0.25 V são 128 passos × 10 ms = **1.28 s**. A cada dez
   minutos, com perda média de ~40% durante o varrimento, dá **~5 Wh** sobre a janela. Desprezável.
   **O problema é acrescentar código de controlo não motivado por evidência**, não o custo.
3. **Há uma alternativa mais barata já identificada.** O caso (b) mede 96.7% com re-ancoragem contra
   93.1% sem. **Re-ancorar periodicamente em `V_oc` é muito menos código que uma busca global**, e se
   o problema for prender-se, resolve-o com uma fração do risco.

**A sequência decidida:**

| # | O quê | Custo |
|---|---|---|
| 1 | **Caso (c) em HITL.** A planta conhece o máximo verdadeiro, portanto mede-se o bloqueio **sem firmware novo** | meio dia |
| 2 | Se prender: **re-ancoragem periódica**, e medir outra vez | um dia |
| 3 | Só se a re-ancoragem não chegar: **busca global** | — |

`[F]` **O ponto 1 não precisa da `mppt_global_sweep()`.** O `MaxPowerCache` do lado Python já dá o
máximo verdadeiro a cada trama. A função só é necessária na **bancada com uma sub-string real ao
sol**, onde não há verdade conhecida — e isso está a duas contingências de distância: exige que o
DEEC falhe **e** que se vá pelo caminho do sol.

`[I]` Confiança alta na sequência. O que a mudaria: se o caso (c) mostrasse bloqueio profundo e
persistente, com perda muito acima dos ~196 Wh estimados. Aí o ponto 3 pode saltar o 2.

### E.0.2 O que o caso (c) mediu, e a decisão que inverteu

`[F]` **29 de agosto de 2026. A sequência acima correu ate ao fim e o ponto 3 foi executado.**
O ponto 1 mediu bloqueio, o ponto 2 foi eliminado — a re-ancoragem nao resolve sombreamento
estatico, porque dispara em transitorios e aqui nao ha transitorio — e a busca global foi escrita.

**Seis cenarios: tres profundidades de sombra x duas topologias de bypass.**

| Cenario | Pico global | Alcancavel | P&O so | **Com varrimento** |
|---|---|---|---|---|
| 0.60, 2x42 | 186.6 W @ 50.8 V | 186.6 W | 100.0% | **100.0%** |
| 0.60, 3x28 | 186.9 W @ 31.9 V | 186.9 W | 99.8% | **100.0%** |
| 0.44, 2x42 | 139.6 W @ 23.8 V | 137.8 W | 98.7% | 98.7% |
| 0.44, 3x28 | 186.9 W @ 31.9 V | 186.9 W | 73.7% | **100.0%** |
| 0.20, 2x42 | 139.6 W @ 23.8 V | 62.5 W | 44.8% | 44.8% |
| 0.20, 3x28 | 186.9 W @ 31.9 V | 186.9 W | 33.4% | **100.0%** |

`[F]` **A perda de seguimento e zero nos seis.** Toda a perda que resta e do limite inferior de
referencia, e existe so na topologia 2x42.

**A estimativa de ~196 Wh assentava numa perda suposta de 30%. A medida e 66.6%**, ou seja o dobro
— mas so sob 3x28, e a fatia de tempo continua por estabelecer, portanto o numero ainda nao
converte em Wh.

### E.0.3 As duas decisoes sao inseparaveis, e e o resultado mais forte

`[F]` **O alinhamento dos grupos com os paineis nao entrega nada sozinho.** Compara a coluna "P&O
so": 137.8 W nas duas topologias a 0.44, e 62.5 W nas duas a 0.20. O 3x28 move 124 W de
"inalcancavel" para "alcancavel" e o seguidor nao os colhe.

`[F]` **E o varrimento global nao recupera nada sozinho.** Sob 2x42 o pico global fica a 23.8 V,
abaixo do `V_REF_MIN_V` de 30 V **e abaixo do `V_bus/D_MAX` de 26.67 V**. Nao e uma limitacao de
gama de procura: esta fora do envelope fisico de um conversor buck, que nao eleva 23.8 V para 24 V.
Nenhum algoritmo la chega.

**Juntas, em sombra funda, 62.5 W passam a 186.9 W — tres vezes.** Uma decisao de topologia de PCB
e um algoritmo de firmware que se validam mutuamente e valem zero em separado. Os guias
tratavam-nas como escolhas independentes.

`[I]` **Reserva sobre o modo como foi medido, e e para o relatorio.** O intervalo de varrimento e
de 600 s em voo, o que da 1.32 s em 600, ou **0.22% do tempo**. Nos ensaios foi comprimido para
metade do comprimento da corrida, de modo a haver exatamente um varrimento por caso. O caminho
exercitado e o de voo — contador, guardas, pedido —, so o relogio muda; mas **a janela de medicao e
posterior ao varrimento, portanto o custo do proprio varrimento nao esta dentro dos valores de
captura acima.**

### E.0.4 Duas licoes de metodo do dia

`[F]` **Um numero que se move com a fase do relogio nao mede nada.** A primeira corrida com
varrimento deu 100.0% no caso mais severo e foi aceite; a mesma configuracao com o intervalo
ligeiramente diferente deu **1.4%** no mesmo caso. O reporter mediava as ultimas 5000 tramas sem
saber se eram repouso ou varrimento, e a media de uma rampa deu 55.2 V e 55.5 V, que nao sao picos
de curva nenhuma.

`[F]` **E um bloco de repouso longo nao e prova de nada por si.** Com o intervalo a 600 s, um caso
correu ate ao fim com **zero tramas de varrimento** e o relatorio chamou-lhe assente. Teria
certificado uma corrida em que o algoritmo sob teste nunca executou — o mesmo modo de falha do
teste de escuridao que passou por nunca ter havido nada a parar. O `report_shading` exige agora
**um varrimento completo antes do bloco**, e nao so um bloco comprido.

## E.1 Porque o (c) foi acrescentado

**Fecha a pergunta de missão.** Sem sombreamento na matriz, o HITL não distingue se a perda de
tracking é o valor da escada uniforme (2 a 4%) ou algo muito maior.

O simulador já deu o limite: com sombra funda, o P&O captura **42% e perde 58%**. O HITL com
firmware real confirmaria que o firmware embarcado se comporta igual.

`[I]` **Prioridade baixa, e vale dizer porquê.** É verificação, não descoberta: o número já existe
em simulação, e o HITL confirmaria que o firmware o reproduz. Exige integrar o `pdu_shading` na
planta, com múltiplos máximos locais. Alto custo, baixo valor marginal face aos itens que ainda
descobrem coisas.

## E.2 O (d) tal como formulado não expõe nada, e isso é uma lição

`[F]` **Medido a 15 de agosto: 99.81% de η, contra 99.76% do caso (a). Melhorou 0.05 pontos.**

O caso existe para testar uma previsão do modelo de controlo: a baixa irradiância a malha assenta em
**20.8 ms**, acima dos 10 ms do período do P&O, portanto o seguidor perturba antes de a malha ter
acabado de responder.

**O resultado nulo era do teste, não do sistema.** O estímulo é uma fração fixa da irradiância —
0.26% por 10 ms — e a 100 W/m² isso são 0.26 W/m² por período contra 2.6 a 1000. **Dez vezes mais
fraco em termos absolutos.**

`[F]` **O (d2) aplica a taxa do bordo de nuvem à mesma irradiância baixa, e aí o efeito aparece:**

| | 1000 W/m² | 100 W/m² |
|---|---|---|
| η sob estímulo | 96.24% | **93.93%** |
| pior instante | 70.23% | **60.09%** |

**2.31 pontos percentuais, e dez pontos no pior instante.**

`[I]` **A lição de método: um resultado nulo obriga a perguntar primeiro se o estímulo era
suficiente.** A formulação do guia — "baixa irradiância, MPP a 35 a 38 V" — não especifica o
estímulo, e com uma fração fixa o efeito não pode aparecer. **A formulação correta é: a mesma taxa
absoluta de variação, a irradiâncias diferentes.**

`[I]` Reserva sobre a magnitude, confiança média: parte dos 2.31 pontos pertence ao **planalto de
potência** e não à lentidão da malha. No fundo da rampa a irradiância chega a 15 W/m² e o array dá
cerca de 3 W, onde a diferença entre dois passos de 0.25 V cai abaixo do ruído. Separar-se-ia
limitando o piso a 50 W/m². O resultado principal não depende disso.

### E.4.1 E há um ponto de comparação externo que favorece este seguidor

`[F]` **A baixa irradiância é onde os MPPT comerciais falham, e está medido em voo.** O relatório do
ETH sobre a AtlantikSolar (Oettershagen, *arXiv:1703.07385*) documenta duas coisas a partir das
tensões registadas num voo de 28 horas:

1. O MPPT atinge **97% no máximo mas cai para 70%** a baixa potência de entrada (§2.3).
2. **A baixa irradiância os MPPT falham em seguir o ponto de máxima potência**, até `t = 7.77 h` de
   tempo solar — comportamento que o relatório classifica como sub-ótimo e que *"needs improvement"*.

E o mesmo relatório mostra que isso **domina** o outro efeito que se poderia suspeitar: o
sombreamento pela cauda ocorre até `t = 6.26 h` e vale menos de 10% de `P_solar`, enquanto o
seguimento imperfeito persiste mais de uma hora e meia para lá disso.

| | AtlantikSolar, MPPT comercial, em voo | Este projeto, em HITL |
|---|---|---|
| Baixa irradiância | **falha em seguir o MPP** | **93.93% sob a taxa de nuvem** |
| Baixa potência de entrada | η cai a 70% | não aplicável, é conversão |

`[I]` **Confiança média na comparabilidade, alta no valor argumentativo.** Não são a mesma medição —
um é conversão medida em voo com irradiância real, o outro é seguimento medido contra um máximo
conhecido — e o relatório não quantifica quanto do MPP se perdeu. **Não escrever que este seguidor
bate o da AtlantikSolar.**

O que se pode escrever, e é forte: **o regime em que os MPPT comerciais falham demonstradamente é o
regime que esta matriz mede explicitamente**, e o caso (d2) existe precisamente porque o (d) não
tinha estímulo suficiente para o expor. Terceiro caso independente de MPPT comercial abaixo da
especificação — 88.84% no programa LEEUAV, 92.4% no Saloio, e aqui uma falha de seguimento — e o
primeiro medido em voo.

## E.3 Os critérios de aceitação, e o que se aprendeu a medi-los

**(e) Arranque a frio.** O sistema começa em Voc, sem corrente, e tem de chegar ao MPP.
**Encontrou dois defeitos de firmware.** Ver a Parte J.

**(f) Limite de corrente.** `[F]` **O limite é inatingível com a bateria carregada.** A 24 V, os
284 W do array a 25 °C são 11.6 A e mesmo os 324 W a −20 °C são 13.1 A, contra um limite de 14 A.

Corre-se **ao piso da 6S, 20 V**, onde o barramento é `20 + 0.05·i` e os 306 W a 0 °C resolvem para
14.8 A. **Não é artifício:** uma bateria no mínimo com o painel frio é o amanhecer depois de uma
noite longa, que é exatamente quando se pede ao conversor tudo o que o array tem.

**(g) Libertação.** Quando o limite deixa de morder, a CV tem de retomar sem o integrador saturado
provocar um salto.

---

# PARTE F — O teste que dá o entregável: o η de tracking

## F.1 O que é

```
                energia realmente colhida
  η_tracking = ────────────────────────────
               energia disponível no MPP
```

Se a irradiância estivesse parada, o P&O ficaria no MPP e o `η` seria ~100% (menos o pequeno
ripple de perturbação). **Com a irradiância a mudar, o algoritmo anda sempre atrás**, e a
diferença é a perda de tracking.

## F.2 Porque só o HITL o mede

**O modelo de energia não sabe.** Assume um número.

**Nenhum datasheet diz.** É propriedade do algoritmo e do sistema, não de um componente.

**A bancada não consegue.** Precisarias de gerar transitórios de irradiância reproduzíveis, o que
exige um simulador de painel programável.

**E o cálculo analítico não chega**, porque o P&O é um algoritmo discreto com histórico.

`[I]` É por isto que o HITL é o instrumento central da coluna: é o único que mede esta grandeza.
**E desde 15 de agosto o argumento deixou de ser argumento: os números existem.**

## F.3 Como se mede, e as duas armadilhas

O modelo conhece a curva P-V a cada instante, portanto **sabe qual seria o MPP ideal**. Integra as
duas potências ao longo do teste e divide.

**Armadilha 1: a janela.** Um η que inclua o arranque a frio mede a caminhada do seguidor desde o
circuito aberto, não o tracking. O `run_hitl.py` calcula um **majorante** do tempo dessa caminhada —
`(Voc − V_mpp) / MPPT_STEP_V` passos, cem tramas cada — e reporta o η assente a partir daí, além do
global. Verificado contra nove corridas de 100 a 1000 W/m² e −20 a 60 °C: o majorante fica **um a
dois passos além** do instante em que o array chega a 0.1% do pico, sempre do lado longo.

**Armadilha 2: o custo do denominador.** O `array.maximum_power()` custa um varrimento de vinte mil
pontos. Com a irradiância a mudar a cada trama, isso são 8×10⁸ operações por corrida. A solução é
tabelar **a potência de pico a dividir pela irradiância** — uma razão suave e quase plana — e
interpolar: o erro fica na sexta casa decimal, onde interpolar a potência diretamente perderia a
quarta. **Isto é o denominador de um número que se reporta como 99.99%**, portanto a distinção não é
académica.

## F.4 O que a literatura diz, e onde os teus números caem

| Condição | Perda de tracking | Fonte |
|---|---|---|
| Lógica ideal, irradiância uniforme | ~0.1% média mensal | Martinez-Lopez 2022 |
| **O teu, assente, uniforme** | **0.01%** | **medido, 15 ago** |
| Dinâmico EN50530 com conversor real | ~1.7% | Ishaque 2014 |
| **O teu, manobra a 30°/s** | **0.24%** | **medido** |
| Campo real, parcialmente nublado | ~3.5% | Hohm-Ropp 2003 |
| **O teu, bordo de nuvem a 5%/10 ms** | **3.76%** | **medido** |
| **O teu, bordo de nuvem a 100 W/m²** | **6.07%** | **medido** |
| Sombreamento parcial | dezenas de % | literatura PSC |

`[I]` **A concordância com o Hohm-Ropp é notável e não foi procurada.** O campo real parcialmente
nublado dá 3.5% e o teu bordo de nuvem dá 3.76%, por caminhos completamente independentes — um por
medição de campo em 2003, o outro por simulação com firmware real em 2026.

## F.5 E o contexto que mudou

O plano original dava ao tracking 450 a 900 Wh de impacto no orçamento de 7 dias. **Os varrimentos
mostram 76 Wh.**

Isso não retira valor ao teste, **muda o argumento**. O tracking não é o fator dominante da
viabilidade, que é a janela de missão. É o **maior fator que esta coluna consegue medir**, e o
HITL é o único instrumento que o quantifica.

`[I]` A questão em aberto é se o sombreamento o promove de comparável a dominante. O teste (c) é
o que responde.

---

# PARTE G — O que o HITL não testa

Declará-lo é parte do valor do documento.

## G.1 Eficiência de conversão

**Circular por construção.** A planta simulada não tem perdas de comutação nem de condução reais;
se as tivesse, terias de as assumir, e o resultado seria o que assumiste. **Isso é bancada.**

## G.2 Ruído analógico

O HITL entrega números limpos ao firmware. A placa real entrega ADC com ripple, offset e ruído de
comutação.

`[I]` **É a única incógnita que resta nas margens de controlo.** O modelo assume sensores ideais, e
as margens de 67 a 87° foram calculadas nessa base.

`[F]` **E ganhou uma consequência nova a 15 de agosto.** O `P_ZERO_W` — o limiar abaixo do qual o
seguidor considera que não há gradiente a comparar — é derivado como **dois LSB de corrente à tensão
do barramento, 0.155 W**. Depende portanto do `ADC_VREF_V`, e o `guia_placa_v4` identifica um pico
de ~18 dB de ressonância no rail que alimenta o `VREF+`. A margem é grande, mas a ligação existe.

## G.3 Timing real — **fechado a 15 de agosto**

O passo travado não valida se a rotina de controlo cabe nos 100 µs disponíveis. Nada aqui consulta
um relógio, portanto o tempo que a rotina demora não tem consequência nenhuma no resultado — que é a
virtude do método e ao mesmo tempo o seu ponto cego.

`[F]` **Medido no Nucleo-G474RE com o contador do DWT**, a 170 MHz, com modo boost, flash a 4
estados de espera, prefetch e as duas caches ligadas — a configuração de produção.

| | típico | pior caso | % dos 17 000 ciclos |
|---|---|---|---|
| **hard float** | 133 | **207** | **1.22%** |
| soft float | 1578 | 1695 | 9.97% |

**Sobram 16 793 ciclos** para o ADC, a escrita no HRTIM e a entrada e saída da interrupção, que
juntos são centenas de ciclos, não milhares.

`[I]` **A v4 chamava a isto "a única incógnita de timing do projeto" e mandava fazê-lo cedo.** Fazer
cedo foi acertado; chamar-lhe incógnita era pessimista. **E o resultado secundário vale por si:**
mesmo com o ABI de vírgula flutuante mal configurado — o mecanismo realista de degradação, um
literal sem sufixo `f` — o firmware caberia com 10% do período. O rácio de 8.2× entre as duas
compilações é também a prova de que a FPU está a ser usada.

**Âmbito declarado:** mede o `control_step` isolado. A ISR completa é maior.

**O toggle de GPIO continua a valer para uma coisa:** confirmar que a ISR dispara mesmo a 10 kHz e
não a outra frequência por erro de configuração de relógio. Faz-se uma vez, no bring-up.

## G.4 Comportamento térmico

A planta simulada aquece segundo um modelo de primeira ordem calibrado no datasheet do indutor, o
suficiente para exercitar o caminho de derating. **Não é suficiente para prever uma temperatura de
disparo.** O envelope térmico é bancada.

## G.5 Modos de falha de hardware

Uma solda fria, um componente errado, um pico de tensão a matar um MOSFET. Nada disso está no
modelo.

## G.6 A deteção de painel ausente

`[F]` **Não é testável aqui, e a razão é estrutural.**

De noite a bateria carrega o condensador de entrada através do díodo de corpo do Q1, o que deixa o
`VIN` perto de 23 V — acima do UVLO de 18 V, e é por isso que a deteção existe. **O modelo da
planta não representa esse caminho** (ver D.1.5).

**Consequência:** a máquina de estados testa-se no PC com o `test_supervisor.c`, que cobre a
deteção com **31 verificações**, e a condição física testa-se na placa.

## G.7 O trip por hardware — testado desde 20 de agosto, e o que revelou

`[F]` **Até 20 de agosto a sobrecorrente não chegava ao firmware por caminho nenhum.** O
`hal_fault_active()` devolvia sempre falso e o supervisor não comparava o `i_out` com o `I_TRIP_A`
em lado nenhum. O comentário do `hal_hitl.c` que afirmava o contrário estava errado.

A política de faltas inteira — disparo, cooldown, orçamento de tentativas, latch — só era
exercitada por testes unitários que passavam o `fault` como argumento. Foi exatamente aí que o
`FAULT_COOLDOWN_S` esteve errado por um fator de cinco durante semanas.

### G.7.1 A correção põe o comparador onde ele vive

Na placa, o COMP1 compara a corrente de saída com um limiar posto por um DAC e dispara a entrada de
falha do HRTIM, que abre o andar em menos de um microssegundo **sem o software participar**.
Portanto **o modelo é dono dele**: a planta compara o `i_L` com o `I_TRIP_A` **dentro de cada
subpasso**, mantém o latch, e abre o andar. O firmware observa-o por um bit na trama de entrada, e
devolve o pedido de limpeza por um bit na de saída.

**Duas decisões que não são óbvias.**

Primeira: um andar aberto representa-se com `pwm_on = False`, **nunca com `duty = 0`**. Duty zero
tem o lado baixo a conduzir o período inteiro, e são circuitos diferentes. Foi assim que a corrente
do indutor foi a −328 A da primeira vez.

Segunda: a limpeza é **por nível, não por flanco**, porque a entrada de falha do HRTIM também é.
Limpar com a condição ainda presente volta a latchar no subpasso seguinte, e é essa a realidade que
a política de retry tem de sobreviver.

**O `I_TRIP_A` é lido do `params.h`, não copiado.** Uma constante copiada envelhece em silêncio,
que é o que o `check_constants.py` fez quando reportou o cooldown antigo um dia depois de o header
mudar.

### G.7.2 O quarto defeito, e é de outra classe

`[F]` **O `hal_fault_clear()` estava declarado no `hal.h`, implementado vazio, e nunca chamado por
ninguém.** Duas ocorrências em todo o `firmware/`.

Como a entrada de falha do HRTIM latcha, o `fault` continuava asserido depois do cooldown
**independentemente de a condição ter passado**. O ramo

```c
if (fault || too_hot) {
    s->ticks_in_phase = 0;
    if (++s->retries >= FAULT_MAX_RETRIES) { s->latched = true; }
    break;
}
```

era portanto **sempre verdadeiro**. Qualquer falha, mesmo transitória, gastava o orçamento inteiro
e acabava latched, e o `enter(s, SUP_STOP)` a seguir era código inalcançável em hardware real.

O supervisor ganhou uma fase de limpeza antes de julgar: pede a limpeza uma vez por episódio,
espera um tick, e só depois decide se a condição persiste.

`[I]` **A classe é diferente dos três defeitos anteriores.** Aqueles eram de **interação** — cada
função fazia o que documentava, e o defeito estava no que faziam umas às outras. Este é de
**omissão**: uma peça declarada, nunca ligada, e estruturalmente invisível aos testes unitários,
porque estes forneciam eles próprios o argumento que a peça em falta devia limpar.

### G.7.3 Requisito que isto cria para o `hal_board.c`

**O `hal_fault_clear()` da placa tem de limpar mesmo a flag de falha do HRTIM.** Se não limpar, o
rearme não funciona na placa como funciona aqui, e o conversor latcha à primeira falha, mesmo
transitória.

---

# PARTE H — Os resultados medidos

`[F]` **Todos de 15 de agosto de 2026, contra firmware real.** A coluna "previsto" vem do modelo
médio com `R_L = 23.1 mΩ`, que **não corre este código**.

| Teste | Previsto | **Medido** |
|---|---|---|
| Arranque a frio de Voc ao MPP | ~5.8 ms, sem estagnar | **estagnava, por duas razões; corrigido** |
| η assente, condições constantes | — | **99.99%** |
| η na manobra a 30°/s | ~99.7%, mínimo ~98% | **99.76%, pior instante 98.53%** |
| η no bordo de nuvem | ~96.7% com re-ancoragem, ~93.1% sem | **96.24%, sem re-ancoragem** |
| η a baixa irradiância, taxa de nuvem | — | **93.93%, pior instante 60.09%** |
| Handoff CV → CC | 14.00 A, sem chattering, poucos ms | **14.000 A, uma transição, regulada em 7.8 ms** |
| Regresso CC → CV | sem sobredisparo de windup | **+0.280 A sobre o permanente: passa** |
| Sombreamento profundo, 2x42 | captura ~42% | **44.8%, e o resto e inalcancavel** |
| Sombreamento profundo, 3x28 | — | **33.4% com P&O so, 100% com varrimento** |
| **Trip por hardware, caso (i)**, 20 ago | trip em <1 período; sem latch | **1 trama; firmware soube 972 depois** |

## H.0 Caso (i) — duas células em curto no pack

**Previsão, escrita no `expectation` do caso antes de correr:** o comparador dispara ~58 µs depois
do curto, dentro de um período de controlo, portanto ganha à malha de corrente de 10 kHz; e não
latcha, porque depois do rearme o limite inferior dinâmico segura `d·v_pv` em `v_bus` e o indutor
não vê tensão.

| | |
|---|---|
| Curto no frame | 9026, de 24 para 16 V |
| Comparador dispara | frame 9027, **uma trama depois** |
| `i_L` no disparo | 23.29 A, duty 0.5136, `v_bus` 17.12 V |
| Firmware vê a falha | frame **9999** |
| Limpezas emitidas | 1 |
| Fases | `stop → precharge → running → fault → stop → precharge → running` |
| Latch | não |

`[F]` **Entre o hardware abrir o andar e o software saber disso passam 972 tramas, ou 97 ms.** Três
ordens de grandeza. É a demonstração medida das camadas de proteção que o guia da placa descreve, e
é o número que vale a pena citar.

E confirma uma decisão de projeto que era só argumento: durante esses 97 ms o firmware continuou a
comandar duty contra um andar aberto. **É por isso que o rearme faz `control_init()` e ressemeia o
P&O.** O caso mostra que essa reinicialização não é zelo, é necessária.

**Sobre a ausência de latch, e é resultado, não falha do teste.** Depois do rearme o limite inferior
dinâmico põe `d·v_pv = v_bus`, onde o indutor mal vê tensão, portanto a condição não se repete e o
orçamento nunca se gasta. **Um latch exige avaria de hardware**, que é precisamente o que o
comentário do supervisor diz que ele representa. A previsão anteviu isto.

**Honestidade sobre o estímulo:** duas células em curto num pack 6S é um modo de falha real de
Li-ion, mas o que se valida é a **política**, não o cenário. Um curto franco seria mais severo e
**não é modelável aqui**: com `r_batt` a 5 mΩ o nó de saída tem constante de tempo de 23 µs contra
um subpasso de 10 µs, e o integrador diverge. Isso seria reportar um artefacto.

## H.1 O arranque a frio, depois das correções

| | |
|---|---|
| Corrente a fluir | trama **1665** após o arranque |
| A 999, 1000 e 1001 W/m² | **a mesma trama, ao dígito** |
| η assente | **99.99%** |
| `V_pv` | 48.46 V contra um pico de 48.42 V |
| Dither | dois passos de `MPPT_STEP_V`, centrado no pico |

**A reprodutibilidade entre irradiâncias vizinhas é o resultado, não a eficiência.** Antes da
correção, a trama de libertação saltava de 6054 para 2727 com uma variação de 0.1% na irradiância.

## H.2 O limite de corrente, e três instantes que não se devem confundir

`[F]` Ao piso da bateria, 20 V, com o painel a 0 °C e um degrau de 400 para 1000 W/m²:

| Instante | O que acontece |
|---|---|
| **0.60 ms** | pico de **19.763 A** — física do LC, nenhuma malha o evitaria |
| **7.80 ms** | corrente **regulada dentro de 2% de 14 A, e fica** |
| 34.9 ms | a flag `cc_active` acende |

`[I]` **A `cc_active` não é uma boa métrica de regulação**, e foi assim que se mediu à primeira. Ela
marca `d_cc ≤ d_cv`, ou seja **qual malha detém o duty**. Durante 27 ms é a malha CV que está a
segurar a corrente perto do limite sozinha.

**E isso funciona aqui por uma razão que não é robustez:** o array mal ultrapassa o limite, portanto
o que a CV comanda por sua conta está perto do que a CC comandaria. **Com um array maior, ou um
barramento mais baixo, o excesso durante esses 27 ms seria proporcionalmente maior.**

**O pico é sobretudo o degrau.** Uma mudança instantânea de irradiância entrega a diferença toda ao
condensador de entrada de uma vez. Com uma rampa à taxa mais dura de toda a matriz — 5% por 10 ms —
o pico é **14.393 A**, ou seja 2.8% acima do limite em vez de 41%.

| | pico | % da margem 14 → 22 A |
|---|---|---|
| Degrau instantâneo | 19.763 A | 72% |
| Rampa a 5%/10 ms | **14.393 A** | **4.9%** |

`[I]` **Discrepância por resolver.** O `guia_placa_v4`, I.1, prevê 21 A a 0.5 ms para um degrau de
+50% e a malha CC a engatar a 1.4 ms. O degrau medido é de +150% e deu **menos** pico, e a regulação
chegou a 7.8 ms em vez de 1.4. As premissas do guia — tensão de barramento e ponto de partida — não
estão declaradas, portanto **os números não se comparam ainda**. Resolver antes de citar qualquer
concordância.

## H.3 O que estes números fazem à re-ancoragem

`[F]` **A v4 previa 93.1% sem re-ancoragem e 96.7% com. Mede-se 96.24% sem.**

O ganho atribuído à re-ancoragem não sobrevive. E não é a primeira vez: o `guia_simulacoes_v3` e o
`guia_sombreamento_v3` já registavam, para sombreamento parcial, que **a re-ancoragem não ajuda** —
42.1% de captura com e sem.

**Deixa de ser trabalho pendente e passa a decisão fechada: não se implementa.**

`[I]` Confiança média em que os 96.7% fossem apenas uma estimativa otimista. Alternativa não
excluída: a previsão foi feita com outro passo de MPPT ou outro modelo de malha. **Vale confirmar
antes de citar na tese** — é o tipo de número que um júri pede para justificar.

## H.4 Níveis de confiança

`[I]` **~95%** de que o HITL quantifica o η de tracking com exatidão. A lógica depende só da
planta conhecida, o Martinez-Lopez sustenta o método, e a concordância independente com o
Hohm-Ropp no bordo de nuvem é evidência a favor.

`[I]` **~75 a 80%** de que as margens se mantêm na placa sem afinação. O atraso digital custa
3.6 a 5.3° no crossover. **A incógnita que resta é o ruído analógico**, não o atraso.

---

# PARTE I — O plano de execução

## I.1 Pré-requisitos

| Item | Estado |
|---|---|
| Nucleo-G474RE | comprado; **revisão de silício `0x2003`, marcação X** |
| HAL abstraída | ✔ contrato definido, implementação para PC escrita |
| Protocolo de tramas | ✔ definido e verificado nas duas pontas, **22 bytes de saída** |
| Camada de controlo, seguidor, supervisor | ✔ **54 verificações** (11 + 12 + 31) |
| Array como fonte não-linear | ✔ `src/hitl/pv_source.py`, 16 verificações |
| Modelo da planta | ✔ `src/hitl/hitl_plant.py`, **33 verificações**, reconciliada com o `cv_loop_model` |
| **Lançador e registo** | ✔ **`src/hitl/run_hitl.py`, escrito 15 ago** |
| **Matriz de estímulos** | ✔ **`src/hitl/stimuli.py`, oito casos medidos** |
| Orçamento de ciclos | ✔ **medido, `bench/`, 1.22%** |

**As 126 verificações automáticas, discriminadas.** Um agregado sem discriminação é o que produziu
quatro erros de contagem nos guias: ninguém o consegue verificar sem refazer a soma toda.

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

`[F]` **E o formato provou-se outra vez a 20 de agosto.** Ao atualizar esta tabela a soma foi feita
de cabeça duas vezes, dando 122 e depois 125, ambas erradas. Só a discriminação deu 126.

**Nota sobre o `buck_plant.py`, que existe e não serve.** Tem `Vin` como parâmetro constante, por
escolha deliberada, para estudar a resposta ao degrau em malha aberta. **Sem `V_pv` como estado não
há curva P-V.** A planta do HITL nasce ao lado, em `src/hitl/`, sem estragar o que existe.

## I.2 A ordem, e o que dela está feito

**1. A HAL primeiro.** ✔ Feito.

**1b. A planta em Python.** ✔ Feita.

**2. Medir o orçamento da ISR.** ✔ **Feito, 15 ago.** Foi barato e não dependia de nada, tal como
previsto.

**3. Malha CV sozinha, contra o modelo.** ✔ Feito, e é o caso (e).

**4. A malha CC e o seletor.** ✔ Feito, casos (f), (f2), (g).

**5. O P&O.** ✔ Feito, casos (a), (b), (d), (d2).

**6. Os casos difíceis.** Falta o (c). **E antes dele, o trip por hardware** (G.7), que é mais
valioso.

**7. Só então portar para a placa**, trocando a implementação da HAL.

## I.3 O calendário

| Quando | O quê |
|---|---|
| 7 a 14 ago | leitura: AN4539, RM0440 (HRTIM e ADC) |
| 15 a 22 ago | ✔ lançador e matriz. **Feito a 15.** Sobra para os guias |
| 23 a 27 ago | escrita, não depuração |
| 27 ago a 7 set | soldar, bring-up, ensaios |
| **30 de setembro** | **gate: tudo do controlo fechado** |
| outubro | bancada, com o firmware já validado |

`[I]` **O gate de 27 de agosto está cumprido com antecedência.** A condição era chegar lá com a
malha CV a fechar contra o modelo; fecha, com 99.99%. Os onze dias de 27 de agosto a 7 de setembro
ficam só para hardware, que era o objetivo.

**O troço sem folga é agora a escrita**, e o que a protege é os guias estarem corretos quando ela
começar.

---

# PARTE J — O que o HITL encontrou, e o que isso ensina

**Esta parte é nova na v5**, e é a justificação metodológica que a Parte F argumentava em abstrato.

## J.1 A taxa de deteção

**Um único estímulo — o (e), arranque a frio — expôs três defeitos.** Nenhum era detetável pelos
117 testes automáticos de então, e a razão é a mesma nos três: **são defeitos de interação**, não
de módulo.

| # | Defeito | Onde | Porque escapou | Classe |
|---|---|---|---|---|
| 1 | Duty zero lido como low-side a conduzir | lançador e planta | o `test_protocol` não fecha a malha | interação |
| 2 | Semente do seguidor acima do Voc | `main.c` | o `test_mppt` inicializa o seguidor diretamente | interação |
| 3 | Inversão no empate a potência nula | `mppt.c` | não há empate exato nos testes sintéticos | interação |
| **4** | **`hal_fault_clear()` nunca chamada** | `main.c` e `supervisor.c` | **os testes unitários passavam o `fault` como argumento** | **omissão** |

`[F]` **O quarto, encontrado a 20 de agosto ao ligar o caso (i), é de outra classe e vale a pena
separá-lo.** Os três primeiros são de interação: cada função fazia o que documentava, e o defeito
estava no que faziam umas às outras. O quarto é de **omissão** — uma peça declarada no `hal.h`,
implementada vazia, e nunca ligada por ninguém.

**E era estruturalmente invisível.** Um teste unitário que fornece ele próprio o argumento `fault`
nunca precisa de quem o limpe, portanto nenhuma quantidade de testes de módulo o encontraria. Só
aparece quando a fonte do `fault` passa a ser um comparador que latcha, ou seja, quando o modelo
representa o hardware em vez de o simplificar.

`[I]` **É o argumento metodológico mais forte deste capítulo**, mais do que a contagem de defeitos.
Não é *"escrevi testes e encontrei coisas"*; é *"a verificação encontrou uma classe de defeito que
a verificação anterior não podia encontrar, por razões estruturais que se conseguem nomear"*.

## J.2 O defeito que teria voado

`[F]` **O `mppt_init(&mppt, V_REF_MAX_V)` semeava a referência com 62 V.**

O `Voc` vai de 52.2 V a 60 °C até 64.3 V a −20 °C. **A semente só era atingível na ponta fria do
envelope.** Acima do `Voc`, a malha CV desce o duty até ao `d_min`, onde `d·V_pv = V_bus` e a
corrente é nula. Potência zero dos dois lados de uma perturbação, e o P&O sem gradiente não se move.

**Equilíbrio estável em zero, em qualquer dia acima de −20 °C.** Medido: um único valor de duty em
29 001 tramas, três segundos simulados, potência identicamente nula.

**O UAV teria descolado e não colhido nada.**

## J.3 O defeito que não tinha sintoma determinista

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
arredondamento.

**O tempo de arranque não era uma grandeza de projeto.** Na placa, com ruído de ADC em vez de
arredondamento determinístico, o empate quebrar-se-ia em sentidos aleatórios — e podia não quebrar.

**A correção:** manter o sentido quando ambas as leituras estão abaixo de `P_ZERO_W`, que é derivado
como dois LSB de corrente à tensão do barramento, **0.155 W**. Derivado, não escolhido.

`[I]` **A limitação do planalto continua aberta**, e a distinção importa. Ao amanhecer o array dá
alguns watts, muito acima do `P_ZERO_W`, e aí a inversão no empate mantém-se e a referência fica
presa. **O que foi resolvido é potência indistinguível de zero, não planalto real.** O `test_mppt.c`
passou a ter um teste para cada uma das duas.

## J.4 Cinco lições de método

**1. Observar, não inferir.** A referência do seguidor foi inferida três vezes e as três estavam
erradas. O que resolveu foi pôr a grandeza no fio.

**2. Cuidado com a grelha de amostragem.** O `v_ref` oscilava com período de 200 tramas e um
amostrador de 400 em 400 mostrou uma linha reta. A partir desse artefacto construiu-se uma
explicação coerente e falsa.

**3. Um resultado nulo pode ser do teste.** O caso (d) deu −0.05 pontos e parecia dizer que a
lentidão da malha não custa nada. Custa 2.31.

**4. Uma flag de estado não é uma métrica de desempenho.** A `cc_active` diz quem detém o duty, não
se a corrente está regulada. Confundi-las deu um handoff aparente de 34.9 ms onde a regulação
demorou 7.8.

**5. As contagens dos guias não são fiáveis; os números são.** Quatro erros de contagem num dia.
**Nenhum resultado numérico falhou** — a tabela D.1.3 tem oito valores independentes que coincidiram
exatamente com o output. A causa é sempre a mesma: contagens escritas antes de o ficheiro estar
terminado, e nunca revistas porque ninguém as consegue verificar sem refazer o trabalho.

---

## Se só memorizares oito coisas

1. **O HITL substitui o mundo físico por um modelo**, e o firmware não sabe a diferença. É um
   simulador de voo para o teu conversor.
2. **A HAL abstraída é o que torna tudo possível.** O código de controlo é idêntico no HITL e na
   placa; só a camada de baixo muda. Define-a antes de escrever lógica.
3. **O teu setup é SIL com firmware real**, e o orçamento de ciclos no Nucleo é um ensaio à parte.
   Declarar os dois corretamente é um ponto forte.
4. **O η de tracking é o entregável, e o HITL é o único instrumento que o mede.** Não é o fator
   dominante da viabilidade, é o maior que esta coluna consegue quantificar. **99.76% na manobra,
   96.24% no bordo de nuvem, 93.93% a baixa irradiância.**
5. **O que o HITL não vê é ruído analógico, eficiência de conversão e a deteção de painel ausente.**
   Os dois primeiros são bancada. **O trip por hardware saiu desta lista a 20 de agosto** e mede-se
   agora: uma trama para o comparador abrir o andar, 972 até o software saber.
6. **Segundos simulados custam tramas.** O supervisor atua uma vez em cada mil. Dimensiona os
   ensaios em tramas.
7. **Quatro defeitos, e duas classes.** Três de interação, encontrados por um só estímulo, um deles
   não reproduzível. O quarto de omissão, estruturalmente invisível a testes unitários. É a
   demonstração de que o HITL deteta em vez de confirmar, e é o argumento metodológico do capítulo.
8. **A planta está ela própria verificada contra uma descrição independente do conversor.** Quem
   verifica o instrumento é o `cv_loop_model`, e a reconciliação mostrou que **as margens de fase
   são conservadoras por um fator de 1.7**, porque o barramento não é rígido à ressonância.
