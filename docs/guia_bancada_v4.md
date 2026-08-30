# A bancada do PDU v1 — guia completo, do zero

**Versão:** 3, 7 de agosto de 2026. Substitui a v2.
**Estado:** por executar. Fase de outubro, depois de o firmware estar validado no HITL.

**Revisto a 7 de agosto.** Três correções: o pico com o damper era 4.8 dB e é **4.4 dB** (F.3), o
número das janelas de máscara era cinco e são **sete** (C.5), e o impacto do η de conversão no
orçamento passou de 77 para **114 Wh** (I.1).

Este documento explica **o que é caracterizar um conversor, porque medir eficiência é mais
difícil do que parece, que técnicas fazem a medição valer, e como não destruir a placa no
processo**.

---

## Índice

| Parte | Assunto |
|---|---|
| **A** | Projetar contra caracterizar, e o nível de rigor |
| **B** | Eficiência: o conceito e a dificuldade |
| **C** | A técnica que salva tudo: medição em rácio |
| **D** | Os instrumentos, e o que fazer sem eles |
| **E** | O procedimento de bring-up, por ordem |
| **F** | Os ensaios |
| **G** | O envelope térmico |
| **H** | Segurança, e os quatro erros que destroem placas |
| **I** | O que a bancada mede que mais nada mede |

---

# PARTE A — Projetar contra caracterizar

## A.1 A diferença

**Projetar** é decidir o que a placa vai ser: escolher componentes, dimensionar, prever
comportamento. Está feito.

**Caracterizar** é medir o que a placa **realmente faz**. Não o que devia fazer segundo os
datasheets, o que faz.

`[I]` A diferença importa porque as duas quase nunca coincidem exatamente, e a distância entre
elas é informação. Um relatório que diz "prevendo 96.5% e medindo 95.8%, com a diferença atribuída
a X" vale muito mais que um que só apresenta um dos dois números.

## A.2 O Nível 1.5

O projeto usa uma escala informal de rigor:

| Nível | O que significa |
|---|---|
| Nível 1 | cálculo a partir de datasheets, sem medição |
| **Nível 1.5** | **medição em bancada com instrumentos disponíveis, incertezas declaradas** |
| Nível 2 | laboratório calibrado, rastreabilidade metrológica |

**Estás no 1.5, e é o nível certo.** O Nível 2 exige equipamento que não tens e não acrescentaria
nada à conclusão. O Nível 1 não seria caracterização, seria repetir o projeto.

O que torna o 1.5 defensável é **declarar as incertezas**, e é isso que a Parte C serve.

---

# PARTE B — Eficiência: o conceito e a dificuldade

## B.1 O conceito

```
        P_saída       V_out · I_out
  η  = ─────────  =  ───────────────
        P_entrada     V_in · I_in
```

Simples de escrever. Difícil de medir bem.

## B.2 Porque é traiçoeiro

O teu conversor tem eficiência esperada de **~96 a 97%**. Ou seja, a perda é de 3 a 4%.

**Se cada instrumento tiver 1% de erro, o erro na eficiência pode ser 2 a 4%.** Ou seja, da ordem
da própria perda que queres medir.

```
η medido = 96%  ± 3%      →      a perda real está entre 1% e 7%
```

**Isso não é uma medição, é um palpite com decimais.**

## B.3 Porque os erros não se cancelam sozinhos

Quatro grandezas medidas, cada uma com o seu erro. Se `V_in` for lido 1% acima e `V_out` 1%
abaixo, o erro na eficiência é 2%, na mesma direção. Não há nada que os faça cancelar.

**A não ser que os obrigues a cancelar.** É o tema da Parte C.

---

# PARTE C — A técnica que salva tudo

## C.1 Medição em rácio

**A ideia:** medir `V_in` e `V_out` **com o mesmo multímetro, na mesma gama, trocando só as
pontas.**

Se o multímetro tiver um erro de ganho ("lê sempre 0.3% a mais"), esse erro aparece **tanto no
numerador como no denominador** e **cancela-se na razão**.

O mesmo para as duas correntes: as duas tensões dos dois shunts, medidas com o mesmo DMM na mesma
gama de milivolts.

## C.2 O que sobra depois do cancelamento

Duas coisas, e ambas são pequenas:

**A tolerância relativa dos dois shunts.** Se forem ambos de 0.1% e iguais entre si, a razão das
correntes é exata mesmo que o valor absoluto tenha erro.

**A estabilidade do ponto de operação enquanto trocas as pontas.** Em DC estacionário, é estável.

## C.3 O resultado

```
sem a técnica:  ±2%      →  inútil, a perda é 3 a 4%
com a técnica:  ±0.2 a 0.4%  →  perfeitamente utilizável
```

**É o método, não o instrumento, que faz a precisão.** Um DMM modesto com esta técnica bate um DMM
caro sem ela.

## C.4 A medição Kelvin, outra vez

O mesmo princípio que motivou os net ties no PCB, agora do lado dos instrumentos.

Quando medes a tensão aos terminais de um shunt de 2 mΩ, os próprios fios de medição têm
resistência. Se a corrente passar por eles, a leitura fica errada.

**Solução:** dois fios levam a corrente, **outros dois separados** medem a tensão. Como o
voltímetro quase não puxa corrente, os fios de medição não têm queda.

Por isso os shunts de precisão são "de 4 fios", e por isso a placa tem os net ties RJ1 a RJ4.

## C.5 As janelas de máscara, e para que servem

A placa tem **sete** janelas na máscara de solda, sem componentes:

| Janela | Sobre | Para quê |
|---|---|---|
| 1 e 2 | PV+ e GND junto ao J4/MP1 | Kelvin de tensão de **entrada** |
| 3 e 4 | VBUS+ e GND junto ao J5/MP2 | Kelvin de tensão de **saída** |
| 5 | GND ao lado do TP1 | **massa curta de sonda** |
| 6 e 7 | GATE_L e GND ao lado | medir o degrau de Miller no `Vgs` do Q2 |

**As quatro primeiras existem precisamente para a medição de eficiência.** Sem elas, medirias a
tensão com a ponta encostada ao parafuso do terminal, incluindo a queda no terminal e no cabo. Com
14 A, alguns miliohms de contacto valem dezenas de milivolts, e isso entra direto no rácio.

## C.6 Calibração em duas camadas

**Camada 1: os instrumentos de bancada.** Antes de medir a sério, passa uma corrente conhecida
pelos shunts e verifica a tensão. Regista o desvio de cada instrumento.

**Camada 2: os sensores da placa.** Os INA240 calibram-se **contra** a bancada, e os coeficientes
gravam-se em firmware.

`[I]` **A concordância entre as duas camadas é, ela própria, um resultado do relatório.** Se os
sensores da placa e os instrumentos de bancada concordarem a 0.5%, isso valida a cadeia de
medição inteira, incluindo o dimensionamento dos shunts e o ganho dos INA240.

## C.7 Porque a calibração deixou de ser opcional

Boa notícia primeiro: o erro do VREF+ (o 3V3_A vem de um módulo comutado, com 2 a 3% de
tolerância) **cancela-se no rácio de eficiência**, porque os quatro canais escalam com o mesmo
VREF.

Má notícia: **não cancela na potência absoluta**, que é o que alimenta o modelo de missão, nem no
limiar de trip. E o que não cancela em rácio nenhum é a tolerância dos shunts (~1% cada,
diferentes) e dos divisores.

Somando, ficas com **2 a 3% de incerteza** numa quantidade cuja perda a medir é de 3 a 5%.

**Calibração in-situ contra um DMM de referência, em vários pontos de corrente, com os
coeficientes gravados em firmware, é parte obrigatória do procedimento.**

---

# PARTE D — Os instrumentos

## D.1 O que precisas

| Instrumento | Para quê | Requisito |
|---|---|---|
| Fonte DC | simular o painel | 60 V, 8 A, **flutuante** |
| Carga | absorver a saída | 350 W, ajustável |
| DMM | as quatro medições | resolução de mV na gama de milivolts |
| Shunts de precisão | medir corrente | 0.1%, 4 fios |
| Osciloscópio | ver o nó de comutação | 100 MHz chega |
| Termopar ou câmara térmica | envelope térmico | |

**Esta é a lista ideal. A D.2 diz o que existe de facto, e o que se faz sem o resto.**

## D.2 O plano realista, sem compras e sem bateria

`[F]` **A v3 assumia três recursos que não existem: bateria emprestada pela FST, orçamento para
comprar shunts e banco resistivo, e empréstimo de equipamento pelo IST.** Revisto a 20 de agosto.

**O que a FST tem:** fontes DC, multímetros de mão, osciloscópio, ferro, ar quente, cabo, terminais
e alicate de cravar. **Não tem** carga eletrónica, sonda diferencial, DMM de bancada, shunts de
precisão, nem bateria disponível para emprestar. **E não há orçamento para material.**

### D.2.1 O que isso chega para fazer, e é mais do que parece

| Fase | Precisa de | Faz-se com a FST? |
|---|---|---|
| E.1 inspeção, continuidade, curtos | multímetro | sim |
| E.2 alimentação auxiliar, 12 V, 3.3 V, PGOOD | fonte com limite de corrente | sim |
| E.3 micro, SWD, HSI, UART | portátil | sim |
| E.4 calibração dos sensores | fonte, multímetro | sim, com incerteza maior |
| **E.5 primeira comutação a 12 V** | **osciloscópio** | **sim, e é a fase crítica** |
| E.6 potência nominal | algo que absorva 300 W | não |
| F.1 varrimento de eficiência | carga + DMM de bancada | não |
| **F.3 ressonância, por ring-down** | osciloscópio | **sim** |

**Cinco das oito fases, e entre elas a que evita destruir a placa.** O dead-time e a ausência de
shoot-through veem-se a 12 V com o que a FST tem.

### D.2.2 O ring-down substitui o analisador de resposta em frequência

Excitar com um degrau de carga e medir o **decaimento** do nó de entrada. Da frequência de oscilação
sai `f_n`, do decremento logarítmico sai `ζ`. Duas configurações do amortecedor, dois pares de
números, contra os 27.2 e 4.4 dB previstos.

Menos elegante que uma curva de Bode, e chega para validar o modelo de controlo com dois pontos. É o
mesmo princípio da reconciliação de polos feita no HITL a 20 de agosto, que deu 1082 contra 1069 Hz.

### D.2.3 O bring-up não precisa de bateria

A E.2 dizia "alimenta pela bateria" porque o VIN é realimentado a ~23 V pelo díodo de corpo do Q1.
**Uma fonte de bancada a 24 V com limite de 200 mA faz o mesmo e é melhor**, porque tem limite de
corrente e a bateria não tem.

**E o limite de corrente da fonte substitui o fusível que a bancada não tem:** atua em
microssegundos em vez de dezenas de milissegundos, é ajustável, e é reversível. A regra para as
fases E.2 a E.5 é **manter sempre o limite no valor mais baixo que a fase precisa**, e subir por
degraus só depois de o anterior estar verificado.

### D.2.4 Os conectores já estão na placa

Os terminais de parafuso dos J4 e J5 fazem parte dos 122 componentes. Só é preciso fio com terminal
cravado, que a FST tem.

### D.2.5 Perguntar à FST antes de assumir que não há carga

Equipas de Formula Student têm **banco de resistências de descarga do acumulador** para o sistema de
tração. Se existir, é exatamente um banco resistivo de potência, sem custo. Vale a pergunta.

### D.2.6 O laboratório do DEEC, e o que ele acrescenta

`[I]` Confiança ~80% em obter **acesso à bancada**, condicionado a haver quem avalize do lado do
DEEC. Confiança ~15% em empréstimo de equipamento para fora — **não construir plano nenhum sobre
isso**.

**Não se pede emprestado, pede-se bancada.** A placa tem 100 × 100 mm e vai ao laboratório, não o
contrário. Isso muda o pedido de "empresta-me", que é fácil recusar, para "posso usar a bancada",
que é o funcionamento normal do sítio. Em outubro o laboratório está aberto e tem técnico.

**O contacto é a Sónia Pinto**, que orientou o Novoa: a fonte simuladora de painéis usada nos
ensaios de carga dele é do grupo dela, o que dá contexto imediato ao pedido.

| O que acrescenta | Vale no orçamento energético |
|---|---|
| Varrimento de eficiência | ±135 Wh |
| η de seguimento com fonte simuladora | ±114 Wh |
| Envelope térmico a plena potência | 0 Wh |

Contra **239 Wh** de incerteza de modelo já declarada. `[F]` **Nenhum destes decide o veredito da
missão.** O que produzem é o fecho de premissas e a demonstração de que se sabe caracterizar
hardware.

### D.2.7 O plano ao sol, se a fonte simuladora falhar

Uma sub-string de 10 a 14 células C60 ao sol, com uma célula extra em curto-circuito como sensor de
irradiância — `Isc ∝ G`, técnica padrão. O máximo verdadeiro obtém-se pelo varrimento de duty, como
no Novoa.

**Limitação a declarar:** a potência reduzida não extrapola para a eficiência de conversão. **A
eficiência de seguimento extrapola**, por ser uma razão contra o máximo verdadeiro.

`[F]` **E gera trabalho de firmware que não existe.** O varrimento de duty foi afirmado em dois
guias e nunca foi escrito — ver E.0 do guia do HITL.

### D.2.8 Se falhar tudo

`[I]` Produz-se um Nível 1 a tensão reduzida, com comutação verificada em osciloscópio e incertezas
declaradas, e a caracterização a plena potência fica como trabalho futuro **com o impacto
quantificado**. Não é um zero.

Calibração do padrão: a tese do Branco, IST, dezembro de 2024, é **inteiramente numérica**, sem uma
única medição, e passou. Este trabalho, mesmo sem o Bloco 3, tem 126 verificações automáticas, oito
estímulos em HITL, quatro defeitos encontrados e corrigidos, um modelo de controlo reconciliado
contra a planta, e uma placa fabricada e auditada.

## D.3 O que já está comprado

Estêncil de aço inox, encomendado com a placa. Vale a pena por três encapsulamentos difíceis de
soldar à mão sem pasta aplicada: **TDSON-8** (fonte fundida com janelas de pasta), **LQFP48** de
passo 0.5 mm, e **LM5164** com pad térmico exposto.

---

# PARTE E — O procedimento de bring-up

**Não energizes tudo de uma vez.** A placa tem resistências de 0 Ω que isolam secções, e foi
desenhada para permitir isto.

## E.1 Antes de ligar seja o que for

1. **Inspeção visual.** Solda, alinhamento, componentes na orientação certa
2. **Polaridade dos polarizados.** Os três OS-CON e o C42, se populado. Um polímero invertido a
   48 V arde
3. **Continuidade e curtos.** Entre PV+ e GND, entre VBUS+ e GND, entre os rails de 12 V e 3.3 V e
   a massa
4. **Confirmar que o C1 montado é o de 100 V**, não o de 50 V. É a única posição da placa onde o
   componente difere dos treze com o mesmo valor

## E.2 Fase 1: alimentação auxiliar

**Alimenta pela bateria, não pelo painel.** O VIN é realimentado a ~23 V pelo díodo de corpo do
Q1, portanto a cadeia auxiliar arranca sem precisar de fonte de 48 V.

1. Fonte limitada em corrente, digamos 200 mA
2. Subir devagar até 24 V
3. Verificar **12 V** no TP9 e **3.3 V** no TP10
4. Verificar o **LED de rail**, que indica que a cadeia está viva
5. Verificar o **PGOOD** no PB2

**Se algum destes falhar, para aqui.** Não avanças com a alimentação errada.

## E.3 Fase 2: o micro

1. Ligar o SWD e confirmar que o depurador vê o micro
2. Programar um firmware mínimo que só pisque o LED de heartbeat
3. Confirmar que arranca em **HSI** (o cristal é DNP)
4. Confirmar comunicação UART

## E.4 Fase 3: calibração dos sensores

**Antes de qualquer comutação.** Com a placa em repouso e a fonte a fornecer correntes conhecidas:

1. Passar corrente conhecida e ler os dois canais de corrente
2. Aplicar tensões conhecidas e ler os dois canais de tensão
3. Registar os coeficientes e gravá-los em firmware

## E.5 Fase 4: primeira comutação, a potência reduzida

**O primeiro teste de comutação não é a 48 V e 300 W.**

1. Entrada a **12 V**, carga leve
2. Duty muito baixo
3. **Ver o nó de comutação no osciloscópio** com a sonda no TP1 e a massa na janela 5
4. Confirmar dead-time, ausência de shoot-through, overshoot dentro do esperado
5. Subir a tensão por degraus, verificando a cada um

## E.6 Fase 5: potência nominal

Só depois de tudo o anterior estar limpo.

---

# PARTE F — Os ensaios

## F.1 O ensaio principal: varrimento de eficiência

Não precisas de medir a todas as correntes possíveis. **Escolhe pontos fixos.**

| Eixo | Pontos |
|---|---|
| Corrente de saída | 1, 2, 4, 6, 8, 10, 12, 14 A |
| Tensão de entrada | 40, 48, 58 V |

Para cada combinação, as quatro medições em rácio. Constróis uma superfície `η(P_out, V_in)`.

**É isso que vai para o modelo e para o relatório.** Pontos fixos chegam, e é por isso que um
banco de resistências sem programabilidade serve.

## F.2 O ensaio de malha fechada

Com a carga em modo CV (ou a bateria real), verifica que o controlo se comporta como o HITL
previu:

| Verificação | Referência do HITL |
|---|---|
| Assentamento a partir de Voc | ~5.8 ms |
| Handoff CV → CC | sem chattering |
| Trip a 22 A | dispara em < 1 µs |

## F.3 O ensaio que valida o modelo de controlo

Este é o mais valioso do ponto de vista científico e vale a pena fazê-lo bem.

**Mede a ressonância de entrada nas duas configurações:**

| Configuração | Pico previsto |
|---|---|
| Sem o C42 e o R33 (como a placa vem) | **27.2 dB** |
| Com o C42 e o R33 populados | **4.4 dB** |

Estes são os valores no ponto perto de Isc, que é onde o pico é maior. Nos outros pontos:

| Ponto | Sem damper | Com damper |
|---|---|---|
| MPP | 13.2 dB | 4.6 dB |
| baixa tensão | 20.3 dB | 4.7 dB |
| **perto de Isc** | **27.2 dB** | **4.4 dB** |

`[I]` **É validação de modelo com dois pontos**, e vale muito mais no relatório do que chegar lá
com o amortecedor já soldado e não conseguir distinguir o que ele fez.

Se a medição bater com o modelo nas duas configurações, validas a função de transferência inteira,
incluindo o `R_L` de 23.1 mΩ que foi derivado e não medido.

## F.4 O ensaio de MPPT

Uma fonte de bancada não tem curva de painel: é fonte de tensão, não tem MPP. **Para testar MPPT a
sério precisas de um falso painel.**

O mais simples: fonte em série com uma resistência. Isso dá uma curva com máximo de potência, e o
MPPT tem algo para encontrar. Não é uma curva de painel real, mas chega para verificar que o
algoritmo converge.

---

# PARTE G — O envelope térmico

## G.1 O que é

A relação entre a potência processada e a temperatura dos componentes. Diz-te até onde podes ir
antes de alguma coisa ficar quente demais.

## G.2 Porque medes, se já calculaste

O cálculo assenta no **Rth de catálogo**, que é medido em condições padronizadas: uma placa de
referência, uma área de cobre específica, sem convecção forçada.

**A tua placa não é essa.** O Rth real depende do cobre que puseste, das vias térmicas, e da
montagem final.

`[I]` E há uma coisa que o cálculo já disse e a medição vai confirmar: o **envelope térmico não
limita a viabilidade** (0 Wh de impacto no modelo de missão, com 45% de margem). Portanto o ensaio
não é para descobrir um problema, é para **fechar uma premissa**.

## G.3 O orçamento previsto

| Fonte | Dissipação |
|---|---|
| **L2 (indutor)** | **~2.3 W** |
| Q1 (condução + comutação) | ~0.8 W |
| Q2 (condução) | ~0.4 W |
| R30 (shunt de saída) | 0.39 W |
| R29 (shunt de entrada) | 0.21 W |
| Vazamentos de cobre | ~0.4 W |
| Auxiliar | ~0.5 W |
| **Total** | **~5.0 W** |

**O indutor lidera**, e é por isso que o NTC está colado a ele.

## G.4 Como medes

1. Corre a plena potência até estabilizar (10 a 15 minutos)
2. Mede a temperatura do indutor, dos MOSFETs e do LM5164
3. Compara com a ambiente para obter o ΔT
4. Deriva o Rth real: `Rth = ΔT / P`

**O NTC da placa serve para isto**, e a comparação entre a leitura dele e um termopar externo
valida o próprio sensor.

## G.5 Uma nota sobre o auto-aquecimento dos shunts

O R30 dissipa 0.39 W num 2512. A subida de temperatura ronda os 30 a 40 K, e o coeficiente de
temperatura da resistência introduz erro na medição de corrente.

`[I]` É argumento adicional para a calibração in-situ ser feita **com a placa quente**, não a
frio.

---

# PARTE H — Segurança, e os quatro erros que destroem placas

## H.1 A regra da fonte flutuante

**O erro clássico:** ligas a sonda do osciloscópio ao nó de comutação, e o crocodilo de massa da
sonda (ligado à terra da rede pelo osciloscópio) cria um caminho à terra que curto-circuita parte
do circuito. **Destrói a placa num instante.**

**A regra:** se a fonte de alimentação flutua (as saídas não estão ligadas à terra da rede), o
único caminho à terra é a massa da sonda, e podes cravá-la no PGND com segurança.

**Como confirmar:** DMM em ohms entre o borne negativo da fonte e o pino de terra da ficha.
Infinito significa que flutua.

**Disciplina:** todas as massas de sonda só ao PGND, nunca mudar o crocodilo com a placa ligada, e
nenhum outro instrumento aterrado ligado à placa ao mesmo tempo.

Isto cobre a medição do nó de comutação referido à massa, que é 90% do que precisas, e substitui a
sonda diferencial que provavelmente não terás.

**Uma exceção que tens de conhecer:** o Vgs do Q1 é referido ao SW, não ao GND. Ligar a massa de
uma sonda normal ao SW curto-circuita o nó de comutação à massa da bancada. **Só o par do GATE_L é
mensurável com sonda normal**, e a placa tem janelas de máscara para isso.

## H.2 Rampar a fonte, nunca ligar de repente

Os condensadores de entrada sofrem um pico de corrente enorme se ligares uma fonte já ajustada a
48 V.

**Sobe a tensão devagar, de zero até 48 V**, com a placa já ligada.

## H.3 Nunca ligar a bateria diretamente ao J5

`[F]` Este é o mais importante e tem número.

Com a placa desligada, ligar a bateria ao J5 carrega o Cin através do L2 e do díodo de corpo do
Q1. O pico ressonante é da ordem de:

```
I_pico ≈ V / √(L/Cin) = 24 / √(47µ/128µ) ≈ 40 A
```

**O limite de inrush dos OS-CON é 30 A**, dez vezes a corrente de ripple admissível de 3 A,
segundo a exigência da Panasonic.

**Liga sempre através de fonte com limite de corrente ou de um resistor de pré-carga em série.**

## H.4 Fusível e conector polarizado

`[F]` A placa **não tem fusível nem proteção de polaridade inversa.** Foi decisão consciente:
resolve-se no chicote, não no PCB.

Com a bateria invertida no J5, tens curto franco pelo díodo de corpo do Q2, limitado apenas pela
resistência interna de um pack 6S12P de 18650. **Isso não é uma placa morta, é um incidente.**

**Mínimo obrigatório:** fusível de 25 A em linha na perna positiva da bateria, e conector
polarizado no chicote. A placa tem serigrafia de polaridade nos quatro terminais.

---

# PARTE I — O que a bancada mede que mais nada mede

| Grandeza | Porque só aqui |
|---|---|
| **η de conversão** | o HITL não pode: a planta simulada não tem perdas reais, seria circular |
| **Rth real** | o cálculo usa catálogo; o real depende do cobre e da montagem |
| **Ruído analógico** | o HITL entrega números limpos; é a única incógnita que resta nas margens de controlo |
| **Ressonância de entrada** | valida a função de transferência e o `R_L` derivado |
| **Concordância dos sensores** | valida a cadeia de medição inteira |

## I.1 O contexto que mudou

O plano original dava ao η de conversão **±135 Wh** de impacto no orçamento de 7 dias. Os
varrimentos dão **114 Wh**, e o η de tracking dá o mesmo — o que não é coincidência: os dois
multiplicam a colheita da mesma maneira, e as bandas declaradas são igualmente largas.

`[I]` Isso não retira valor ao ensaio. O que ele produz é:

- o número que fecha uma das cinco premissas não mensuráveis do modelo
- a validação do modelo de controlo, com o ensaio das duas configurações do damper
- a validação da cadeia de medição da própria placa
- e a evidência de que sabes caracterizar hardware, que é o que os avaliadores procuram

---

## Se só memorizares cinco coisas

1. **Medição em rácio é o que torna a medição possível** com instrumentos modestos: ±0.2 a 0.4% em
   vez de ±2%. É o método, não o instrumento.
2. **A calibração in-situ deixou de ser opcional.** A incerteza somada dos shunts e divisores é de
   2 a 3%, e a perda a medir é de 3 a 5%.
3. **Bring-up faseado, e alimentado pela bateria.** Auxiliar, micro, calibração, comutação a
   12 V, e só depois potência nominal.
4. **A regra da fonte flutuante substitui a sonda diferencial**, e é a diferença entre medir o nó
   de comutação e destruir a placa.
5. **Nunca ligar a bateria diretamente ao J5.** O pico de ~40 A excede o limite de inrush de 30 A
   dos polímeros.
