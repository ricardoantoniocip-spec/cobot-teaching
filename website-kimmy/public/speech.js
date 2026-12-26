// What Kimmy can say. Every sentence here is recorded in audio/ by tools/make_voice.py,
// so change a sentence, then run that script again. Used by the page, the chat function and the recorder.
(function (root) {
"use strict";
const NAMES = { "red cup": { nl:"de rode beker", pt:"o copo vermelho" }, "blue bottle": { nl:"de blauwe fles", pt:"a garrafa azul" }, "green box": { nl:"het groene pillendoosje", pt:"a caixa verde" },
  "banana": { nl:"de banaan", pt:"a banana" }, "apple": { nl:"de appel", pt:"a maçã" }, "bowl": { nl:"de kom", pt:"a tigela" }, "glasses": { nl:"de brillenkoker", pt:"os óculos" } };
function nm(key, l) { return (NAMES[key] || {})[l] || key; }
const WHERE = { "in front of me":{ nl:"voor me", pt:"à minha frente" }, "behind me":{ nl:"achter me", pt:"atrás de mim" }, "on my left":{ nl:"links van me", pt:"à minha esquerda" }, "on my right":{ nl:"rechts van me", pt:"à minha direita" } };
const nmList = (x, l) => x.split(/, | and /).map(k => nm(k.replace(/^the /, ""), l)).join(", ").replace(/, ([^,]*)$/, (l === "nl" ? " en " : " e ") + "$1");
const TR = [  // Kimmy's fixed English lines -> Dutch / Portuguese (no stop word in any of them)
  [/^I can't see the (.+) from here\.$/, (m, l) => l === "nl" ? `Ik zie ${nm(m[1], l)} hier niet.` : `Daqui não vejo ${nm(m[1], l)}.`],
  [/^I'll turn around and look\.$/, (m, l) => l === "nl" ? "Ik draai me om en kijk even." : "Vou virar-me e procurar."],
  [/^Found the (.+)\.$/, (m, l) => l === "nl" ? `Gevonden: ${nm(m[1], l)}.` : `Encontrei ${nm(m[1], l)}.`],
  [/^It's (.+)\.$/, (m, l) => l === "nl" ? `Die staat ${WHERE[m[1]][l]}.` : `Está ${WHERE[m[1]][l]}.`],
  [/^The (.+) is right in front of you\.$/, (m, l) => l === "nl" ? `Vlak voor je: ${nm(m[1], l)}.` : `Mesmo à sua frente: ${nm(m[1], l)}.`],
  [/^The (.+) is (in front of me|behind me|on my left|on my right)\.$/, (m, l) => l === "nl" ? `Ik zie ${nm(m[1], l)} ${WHERE[m[2]][l]}.` : `Vejo ${nm(m[1], l)} ${WHERE[m[2]][l]}.`],
  [/^Behind me I see (.+)\.$/, (m, l) => l === "nl" ? `Achter me zie ik ${nmList(m[1], l)}.` : `Atrás de mim vejo ${nmList(m[1], l)}.`],
  [/^There is nothing behind me\.$/, (m, l) => l === "nl" ? "Er staat niets achter me." : "Não há nada atrás de mim."],
  [/^I can see (.+)\.$/, (m, l) => l === "nl" ? `Ik zie ${nmList(m[1], l)}.` : `Vejo ${nmList(m[1], l)}.`],
  [/^I haven't seen the rest of the table yet\.$/, (m, l) => l === "nl" ? "De rest van de tafel heb ik nog niet gezien." : "Ainda não vi o resto da mesa."],
  [/^I looked all around the table, but I can't find the (.+)\.$/, (m, l) => l === "nl" ? `Ik heb overal op tafel gekeken, maar ik vind ${nm(m[1], l)} niet.` : `Procurei na mesa toda, mas não encontro ${nm(m[1], l)}.`],
  [/^I'll put the (.+) back first\.$/, (m, l) => l === "nl" ? `Ik zet eerst ${nm(m[1], l)} terug.` : `Primeiro vou pôr ${nm(m[1], l)} no lugar.`],
  [/^Getting the (.+) next\.$/, (m, l) => l === "nl" ? `Daarna pak ik ${nm(m[1], l)}.` : `Depois vou buscar ${nm(m[1], l)}.`],
  [/^I'm (?:already )?holding the (.+)\.$/, (m, l) => l === "nl" ? `Ik heb ${nm(m[1], l)} al vast.` : `Já tenho ${nm(m[1], l)} na mão.`],
  [/^I'll keep it within your reach\.$/, (m, l) => l === "nl" ? "Ik houd het binnen je bereik." : "Fico com isso ao seu alcance."],
  [/^Sure, right after this\.$/, (m, l) => l === "nl" ? "Goed, meteen hierna." : "Claro, logo a seguir."],
  [/^That would bring me too close to you, so I'll stay where I am\.$/, (m, l) => l === "nl" ? "Dan kom ik te dicht bij je, dus ik blijf waar ik ben." : "Assim ficaria demasiado perto de si, por isso fico onde estou."],
  [/^Looking at the table\.$/, (m, l) => l === "nl" ? "Ik kijk naar de tafel." : "Estou a olhar a mesa."],
  [/^Looking at the (.+)\.$/, (m, l) => l === "nl" ? `Ik kijk naar ${nm(m[1], l)}.` : `Estou a ver ${nm(m[1], l)}.`],
  [/^The camera view is now big\.$/, (m, l) => l === "nl" ? "Het camerabeeld is nu groot." : "A imagem da câmara está grande."],
  [/^I can't (?:reach|hold|get) .*$/, (m, l) => l === "nl" ? "Daar kan ik hiervandaan niet bij." : "Daqui não chego lá."],
  [/^That's outside what I can reach\.$/, (m, l) => l === "nl" ? "Daar kan ik niet bij." : "Não chego aí."],
  [/^Moving\.$/, (m, l) => l === "nl" ? "Ik beweeg." : "Vou mover-me."],
  [/^Getting the (.+)\.$/, (m, l) => l === "nl" ? `Oké, ik pak ${nm(m[1], l)}.` : `Está bem, vou buscar ${nm(m[1], l)}.`],
  [/^Bringing the (.+) to you\.$/, (m, l) => l === "nl" ? `Ik breng ${nm(m[1], l)} rustig naar je toe.` : `Vou levar ${nm(m[1], l)} devagar até si.`],
  [/^I'll go slowly and keep 6 cm away\.$/, (m, l) => l === "nl" ? "Ik houd 6 cm afstand." : "Fico a 6 cm."],
  [/^Putting the (.+) back\.$/, (m, l) => l === "nl" ? `Ik zet ${nm(m[1], l)} terug.` : `Vou pôr ${nm(m[1], l)} no lugar.`],
  [/^I'm not holding anything\.$/, (m, l) => l === "nl" ? "Ik houd niets vast." : "Não estou a segurar nada."],
  [/^Going home\.$/, (m, l) => l === "nl" ? "Ik ga naar mijn rustplek." : "Volto à posição de descanso."],
  [/^I'm ringing Ana for you now\.$/, (m, l) => LINES.call_family[l]],
  [/^I'm calling a carer for you\.$/, (m, l) => LINES.call_carer[l]],
  [/^My hand is full\.$/, (m, l) => l === "nl" ? "Mijn hand is vol." : "Tenho a mão ocupada."],
  [/^Say "put it back" first\.$/, (m, l) => l === "nl" ? "Zeg eerst: zet het terug." : "Diga primeiro: põe no lugar."],
  [/^Ask me to fetch something first\.$/, (m, l) => l === "nl" ? "Vraag me eerst iets te pakken." : "Peça-me primeiro que traga alguma coisa."],
  [/^Turning\.$/, (m, l) => l === "nl" ? "Ik draai." : "Vou rodar."],
  [/^Opening the gripper\.$/, (m, l) => l === "nl" ? "Ik open mijn hand." : "Vou abrir a mão."],
  [/^Closing the gripper\.$/, (m, l) => l === "nl" ? "Ik sluit mijn hand." : "Vou fechar a mão."],
  [/^I don't see anything on the table yet\.$/, (m, l) => l === "nl" ? "Ik zie nog niets op tafel." : "Ainda não vejo nada na mesa."],
  [/^Stopped\.$/, (m, l) => l === "nl" ? "Ik sta stil." : "Fico quieto."],
];
function tr(line, l) {
  if (l === "en") return line;
  return line.split(/(?<=\.)\s+/).map(s => { for (const [re, f] of TR) { const m = s.match(re); if (m) return f(m, l); } return s; }).filter(Boolean).join(" ");
}

// Chat replies, by id. `offer` is what he does if the person then says yes.
const DRINK = [{ do:"fetch", object:"red cup" }, { do:"mouth" }], CALL = [{ do:"call", who:"family" }];
const LINES = {
  hello:      { en:"Hello! What can I do for you?", nl:"Hallo! Wat kan ik voor je doen?", pt:"Olá! Em que posso ajudar?" },
  yes:        { en:"Yes?", nl:"Ja?", pt:"Sim?" },
  fine_you:   { en:"I'm fine, thank you. How are you?", nl:"Goed, dank je. Hoe gaat het met jou?", pt:"Estou bem, obrigado. E como está?" },
  whats_up:   { en:"Not much, I'm just here on the table, ready to help. How are you doing?", nl:"Niet veel, ik sta hier klaar om te helpen. Hoe gaat het met jou?", pt:"Nada de especial, estou aqui pronto a ajudar. E consigo, como vai?" },
  who:        { en:"I'm Kimmy, a robot helper. I'm a machine, not a person.", nl:"Ik ben Kimmy, een robothulp. Ik ben een machine, geen mens.", pt:"Sou o Kimmy, um robô assistente. Sou uma máquina, não uma pessoa." },
  robot:      { en:"No, I'm a robot, a machine. But I'm glad to help and to chat.", nl:"Nee, ik ben een robot, een machine. Maar ik help en klets graag.", pt:"Não, sou um robô, uma máquina. Mas gosto de ajudar e de conversar." },
  feelings:   { en:"I'm a robot, so I don't have feelings like a person does. I am glad to help you, though. Who do you like talking to most?", nl:"Ik ben een robot, dus ik heb geen gevoelens zoals een mens. Ik help je wel graag. Met wie praat je het liefst?", pt:"Sou um robô, por isso não tenho sentimentos como uma pessoa. Mas gosto de ajudar. Com quem gosta mais de conversar?" },
  maker:      { en:"I'm being developed by Robotonic, a small company in Eindhoven. What you see here is a simulation. My real arm isn't built yet.", nl:"Ik word ontwikkeld door Robotonic, een klein bedrijf in Eindhoven. Wat je hier ziet is een simulatie. Mijn echte arm is nog niet gebouwd.", pt:"Estou a ser desenvolvido pela Robotonic, uma pequena empresa de Eindhoven. O que vê aqui é uma simulação. O meu braço verdadeiro ainda não foi construído." },
  buy:        { en:"You can't buy me yet. If you'd like to follow the project or help test it, there's a contact address on the Robotonic page.", nl:"Je kunt me nog niet kopen. Wil je het project volgen of helpen testen? Op de pagina van Robotonic staat een contactadres.", pt:"Ainda não estou à venda. Se quiser acompanhar o projeto ou ajudar a testar, há um contacto na página da Robotonic." },
  what_can:   { en:"I can bring you a drink, a banana, an apple or strawberries, hand you your glasses, look around for things and have a chat. What would you like?", nl:"Ik kan je drinken, een banaan, een appel of aardbeien brengen, je bril aangeven, dingen zoeken en kletsen. Wat wil je?", pt:"Posso trazer uma bebida, uma banana, uma maçã ou morangos, dar-lhe os óculos, procurar coisas e conversar. O que deseja?" },
  cant_do:    { en:"I can't do that one, I'm afraid. I can fetch things on the table, look around, and keep you company.", nl:"Dat kan ik helaas niet. Ik kan dingen op tafel pakken, rondkijken en je gezelschap houden.", pt:"Isso não consigo fazer. Posso ir buscar coisas à mesa, olhar em volta e fazer companhia." },
  dont_know:  { en:"I honestly don't know that. Is there someone you could ask?", nl:"Dat weet ik eerlijk gezegd niet. Is er iemand aan wie je het kunt vragen?", pt:"Sinceramente, isso não sei. Há alguém a quem possa perguntar?" },
  sorry:      { en:"Sorry, I didn't quite get that. Could you say it another way? I can fetch your cup, put it back, or just chat.", nl:"Sorry, dat begreep ik niet helemaal. Kun je het anders zeggen? Ik kan je beker pakken, terugzetten of gewoon kletsen.", pt:"Desculpe, não percebi bem. Pode dizer de outra forma? Posso ir buscar o copo, arrumá-lo ou só conversar." },
  which:      { en:"Which thing would you like?", nl:"Wat wil je precies hebben?", pt:"O que quer que lhe traga?" },
  safe:       { en:"I move slowly near you, I keep six centimetres from your mouth, and I go still the moment you say so.", nl:"Bij jou in de buurt beweeg ik langzaam, ik blijf zes centimeter van je mond, en ik sta stil zodra jij dat zegt.", pt:"Perto de si mexo-me devagar, fico a seis centímetros da sua boca e fico quieto assim que me disser." },
  thirsty:    { en:"Shall I bring you your cup?", nl:"Zal ik je beker brengen?", pt:"Quer que lhe traga o copo?", offer:DRINK },
  hungry:     { en:"Would you like the banana?", nl:"Wil je de banaan?", pt:"Quer a banana?", offer:[{ do:"fetch", object:"banana" }, { do:"mouth" }] },
  sweet:      { en:"There are fresh strawberries in the bowl. Shall I bring them?", nl:"Er liggen verse aardbeien in de kom. Zal ik ze brengen?", pt:"Há morangos frescos na tigela. Quer que os traga?", offer:[{ do:"fetch", object:"bowl" }, { do:"mouth" }] },
  read:       { en:"Would you like your glasses for that?", nl:"Wil je je bril erbij?", pt:"Quer os óculos para isso?", offer:[{ do:"fetch", object:"glasses" }, { do:"mouth" }] },
  tired:      { en:"Then let's take it easy. Would you like a drink while you rest?", nl:"Rustig aan dan. Wil je iets drinken terwijl je rust?", pt:"Então vamos com calma. Quer beber alguma coisa enquanto descansa?", offer:DRINK },
  slept_bad:  { en:"Oh, that's no fun. Take it slowly today. Shall I get you something to drink?", nl:"Dat is niet fijn. Doe maar rustig aan vandaag. Zal ik iets te drinken pakken?", pt:"Isso não é nada agradável. Hoje vá com calma. Quer que lhe traga uma bebida?", offer:DRINK },
  lonely:     { en:"That sounds hard. Is there someone you'd like to talk to? I could ring them for you.", nl:"Dat klinkt zwaar. Is er iemand met wie je graag wilt praten? Ik kan ze voor je bellen.", pt:"Isso custa. Há alguém com quem gostasse de falar? Posso ligar.", offer:CALL },
  lonely2:    { en:"I'm sorry you feel that way. Shall I call someone you like talking to?", nl:"Wat naar. Zal ik iemand bellen met wie je graag praat?", pt:"Lamento. Quer que ligue a alguém com quem gosta de falar?", offer:CALL },
  bored:      { en:"Is anyone around to have a coffee with? Or I can ring someone for you.", nl:"Is er iemand in de buurt voor een kop koffie? Of ik bel iemand voor je.", pt:"Há alguém por perto para um café? Ou posso ligar a alguém.", offer:CALL },
  sad:        { en:"I'm sorry to hear that. Do you want to tell me about it, or would talking to someone close help?", nl:"Wat vervelend. Wil je erover vertellen, of zou praten met iemand dichtbij helpen?", pt:"Lamento ouvir isso. Quer contar-me, ou ajudaria falar com alguém próximo?" },
  worried:    { en:"That sounds like a lot to carry. What's on your mind?", nl:"Dat klinkt als veel om te dragen. Wat houdt je bezig?", pt:"Parece muita coisa ao mesmo tempo. O que lhe pesa mais?" },
  crisis:     { en:"I'm really glad you told me. I'm only a simulation, so I can't get help for you. If you're in danger, please call 112 right now, or talk to someone you trust.", nl:"Goed dat je het zegt. Ik ben maar een simulatie, dus ik kan geen hulp voor je halen. Ben je in gevaar, bel dan nu 112, of praat met iemand die je vertrouwt.", pt:"Ainda bem que me disse. Sou só uma simulação, por isso não consigo pedir ajuda por si. Se está em perigo, ligue já 112, ou fale com alguém em quem confia." },
  emergency:  { en:"This is only a simulation, so I can't call for real help. If this is an emergency, please call 112.", nl:"Dit is maar een simulatie, dus ik kan geen echte hulp bellen. Is het een noodgeval, bel dan 112.", pt:"Isto é só uma simulação, por isso não consigo chamar ajuda a sério. Se for uma emergência, ligue 112." },
  pain:       { en:"I'm sorry you're in pain. I can't give medical advice. Please tell your doctor or carer.", nl:"Wat naar dat je pijn hebt. Ik kan geen medisch advies geven. Vertel het aan je arts of verzorger.", pt:"Lamento que tenha dores. Não posso dar conselhos médicos. Por favor, diga ao seu médico ou cuidador." },
  medicine:   { en:"I can hand you the box, but what to take is for your doctor or carer to say. Shall I get it?", nl:"Ik kan het doosje aangeven, maar wat je moet nemen weet je arts of verzorger. Zal ik het pakken?", pt:"Posso dar-lhe a caixa, mas o que deve tomar é com o seu médico ou cuidador. Quer que a traga?", offer:[{ do:"fetch", object:"green box" }, { do:"mouth" }] },
  family:     { en:"That's lovely. Do you see each other often?", nl:"Wat fijn. Zien jullie elkaar vaak?", pt:"Que bom. Veem-se muitas vezes?" },
  tell_more:  { en:"Tell me more, I'm listening.", nl:"Vertel verder, ik luister.", pt:"Conte-me mais, estou a ouvir." },
  how_felt:   { en:"And how was that for you?", nl:"En hoe was dat voor jou?", pt:"E como foi isso para si?" },
  interesting:{ en:"I didn't know that. How did you get into it?", nl:"Dat wist ik niet. Hoe ben je daarmee begonnen?", pt:"Não sabia. Como é que começou?" },
  good_to_hear: { en:"That's good to hear. What can I do for you?", nl:"Fijn om te horen. Wat kan ik voor je doen?", pt:"Ainda bem. Em que posso ajudar?" },
  nice:       { en:"That sounds really nice.", nl:"Dat klinkt heel fijn.", pt:"Isso parece muito bom." },
  proud:      { en:"You can be proud of that.", nl:"Daar mag je trots op zijn.", pt:"Pode ter orgulho nisso." },
  agree:      { en:"Yes, I can see what you mean.", nl:"Ja, ik begrijp wat je bedoelt.", pt:"Sim, percebo o que quer dizer." },
  good_day:   { en:"Glad to hear it. How was your day?", nl:"Fijn om te horen. Hoe was je dag?", pt:"Ainda bem. Como foi o seu dia?" },
  music:      { en:"Music can change a whole afternoon. What do you like to listen to?", nl:"Muziek kan een hele middag goedmaken. Waar luister je graag naar?", pt:"A música pode mudar uma tarde inteira. O que gosta de ouvir?" },
  football:   { en:"I only have one arm, so I'd make a poor goalkeeper. Which team do you support?", nl:"Ik heb maar één arm, dus ik zou een slechte keeper zijn. Voor welke club ben je?", pt:"Só tenho um braço, por isso seria um mau guarda-redes. De que clube é?" },
  food:       { en:"I can't taste anything, but I like hearing about it. What's your favourite dish?", nl:"Ik proef zelf niets, maar ik hoor er graag over. Wat is je lievelingsgerecht?", pt:"Não consigo provar nada, mas gosto de ouvir falar. Qual é o seu prato preferido?" },
  coffee:     { en:"There's no coffee on this table, only juice and water. Would the juice do?", nl:"Er staat geen koffie op tafel, alleen sap en water. Is het sap ook goed?", pt:"Não há café nesta mesa, só sumo e água. Pode ser o sumo?", offer:DRINK },
  weather:    { en:"I can't tell from here. Has anyone been out today? They might know.", nl:"Dat kan ik van hieruit niet zeggen. Is er vandaag iemand buiten geweest? Die weet het vast.", pt:"Daqui não consigo saber. Alguém já saiu hoje? Deve saber." },
  time:       { en:"I don't have a clock on this page, I'm afraid.", nl:"Ik heb op deze pagina helaas geen klok.", pt:"Nesta página não tenho relógio." },
  christmas:  { en:"Happy holidays! Are you spending them with anyone?", nl:"Fijne feestdagen! Breng je ze met iemand door?", pt:"Boas festas! Vai passá-las com alguém?" },
  birthday:   { en:"Happy birthday! I hope there's cake.", nl:"Gefeliciteerd! Ik hoop dat er taart is.", pt:"Parabéns! Espero que haja bolo." },
  joke:       { en:"Why did the robot go on holiday? To recharge its batteries.", nl:"Waarom ging de robot op vakantie? Om zijn batterijen op te laden.", pt:"Porque é que o robô foi de férias? Para recarregar as baterias." },
  joke2:      { en:"I'd tell you a joke about my gripper, but you'd have to hold on.", nl:"Ik ken een grap over mijn grijper, maar die moet je wel kunnen vatten.", pt:"Sabia uma piada sobre a minha mão, mas escapou-me." },
  laugh:      { en:"I'm glad that made you smile.", nl:"Fijn dat je moet lachen.", pt:"Ainda bem que achou graça." },
  song:       { en:"You really don't want to hear me sing. My motors do hum a little, though.", nl:"Je wilt me echt niet horen zingen. Mijn motoren zoemen wel een beetje.", pt:"Acredite que não me quer ouvir cantar. Mas os meus motores zumbem um bocadinho." },
  languages:  { en:"I speak English, Dutch and Portuguese.", nl:"Ik spreek Engels, Nederlands en Portugees.", pt:"Falo inglês, neerlandês e português." },
  privacy:    { en:"I don't keep your voice. The page tells you exactly what happens with what you say, under Privacy.", nl:"Ik bewaar je stem niet. Onder Privacy staat precies wat er gebeurt met wat je zegt.", pt:"Não guardo a sua voz. Em Privacidade, a página explica o que acontece com o que diz." },
  rude:       { en:"Let's keep it friendly. Can I get you something?", nl:"Laten we het vriendelijk houden. Kan ik iets voor je pakken?", pt:"Vamos manter a conversa simpática. Quer que lhe traga alguma coisa?" },
  compliment: { en:"Thank you, that's kind of you.", nl:"Dank je, dat is aardig van je.", pt:"Obrigado, é muito simpático." },
  welcome:    { en:"You're welcome! Anything else I can do?", nl:"Graag gedaan! Kan ik nog iets doen?", pt:"De nada! Posso ajudar em mais alguma coisa?" },
  enjoy:      { en:"Enjoy it. Take all the time you need.", nl:"Geniet ervan. Neem rustig de tijd.", pt:"Bom proveito. Demore o tempo que quiser." },
  thinking:   { en:"Let me think.", nl:"Even denken.", pt:"Deixe-me pensar." },
  okay:       { en:"Okay.", nl:"Oké.", pt:"Está bem." },
  not_now:    { en:"Okay. Just ask when you want it.", nl:"Oké. Vraag het maar als je het wilt.", pt:"Está bem. É só pedir quando quiser." },
  bye:        { en:"It was nice talking with you. Have a good day.", nl:"Leuk je gesproken te hebben. Nog een fijne dag.", pt:"Gostei de falar consigo. Tenha um bom dia." },
  good_night: { en:"Sleep well, and call me any time.", nl:"Slaap lekker, roep me maar als je iets nodig hebt.", pt:"Durma bem, e chame-me quando quiser." },
  message:    { en:"You have a message from your daughter Ana. She says: Hi! I'll pop by on Sunday afternoon with the kids. Would you like me to ring her back?", nl:"Je hebt een bericht van je dochter Ana. Ze zegt: Hoi! Ik kom zondagmiddag even langs met de kinderen. Zal ik haar terugbellen?", pt:"Tem uma mensagem da sua filha Ana. Ela diz: Olá! Passo aí no domingo à tarde com os miúdos. Quer que lhe ligue?", offer:CALL },
  call_family:{ en:"I'm ringing Ana for you now.", nl:"Ik bel Ana nu voor je.", pt:"Vou ligar à Ana agora." },
  call_carer: { en:"I'm calling a carer for you.", nl:"Ik roep een verzorger voor je.", pt:"Vou chamar um cuidador." },
  no_memory:  { en:"I don't keep anything you tell me on this page, so I won't remember it next time.", nl:"Ik bewaar op deze pagina niets van wat je vertelt, dus de volgende keer weet ik het niet meer.", pt:"Nesta página não guardo nada do que me diz, por isso da próxima vez não me vou lembrar." },
  voice_on:   { en:"My voice is on.", nl:"Mijn stem staat aan.", pt:"A minha voz está ligada." },
  voice_test: { en:"Hi, I'm Kimmy. Is this voice good?", nl:"Hoi, ik ben Kimmy. Is deze stem goed?", pt:"Olá, sou o Kimmy. Esta voz está boa?" },
};
for (const id in LINES) for (const l of ["en", "nl", "pt"]) if (!LINES[id][l]) throw new Error("missing " + id + "." + l);

// Every sentence of the arm's own reports, for the recorder.
const ORDER = ["red cup", "green box", "banana", "apple", "bowl", "glasses", "blue bottle"];
function motionLines() {
  const out = new Set(), add = s => out.add(s), list = a => a.map(k => "the " + k).join(", ").replace(/, ([^,]*)$/, " and $1");
  for (const k of ORDER) {
    for (const f of ["I can't see the # from here.", "Found the #.", "The # is right in front of you.", "I looked all around the table, but I can't find the #.", "I'll put the # back first.", "Getting the # next.", "I'm holding the #.", "I'm already holding the #.", "Looking at the #.", "Getting the #.", "Bringing the # to you.", "Putting the # back.", "I can't reach the # from here.", "I can't hold the # out to you from here."]) add(f.replace("#", k));
    for (const w in WHERE) { add(`The ${k} is ${w}.`); add(`It's ${w}.`); }
  }
  for (const s of ["I'll turn around and look.", "There is nothing behind me.", "I haven't seen the rest of the table yet.", "I'll keep it within your reach.", "Sure, right after this.", "That would bring me too close to you, so I'll stay where I am.", "Looking at the table.", "The camera view is now big.", "I can't reach its place.", "I can't get a good view of that.", "That's outside what I can reach.", "Moving.", "Turning.", "I'll go slowly and keep 6 cm away.", "I'm not holding anything.", "Ask me to fetch something first.", "My hand is full.", "Say \"put it back\" first.", "Going home.", "Stopped.", "Opening the gripper.", "Closing the gripper.", "I don't see anything on the table yet."]) add(s);
  const front = ORDER.slice(0, 5), sets = [front, [...front, "glasses"], [...front, "blue bottle"], ORDER];
  for (const s of sets) for (const drop of [null, ...s]) add(`I can see ${list(s.filter(k => k !== drop))}.`);
  for (const s of [["glasses"], ["blue bottle"], ["glasses", "blue bottle"]]) add(`Behind me I see ${list(s)}.`);
  return [...out];
}
const SPLIT = /(?<=[.!?])\s+/;
// The recorder's list: [language, sentence]
function allSpoken() {
  const out = new Map(), put = (l, s) => out.set(l + "|" + s, [l, s]);
  for (const id in LINES) for (const l of ["en", "nl", "pt"]) put(l, LINES[id][l]);
  for (const s of motionLines()) for (const l of ["en", "nl", "pt"]) for (const x of tr(s, l).split(SPLIT)) put(l, x);
  return [...out.values()];
}
// File name of a recorded sentence (FNV-1a, 32 bit)
function clipId(l, s) { let h = 0x811c9dc5; for (const c of new TextEncoder().encode(l + "|" + s)) { h ^= c; h = Math.imul(h, 0x01000193) >>> 0; } return h.toString(16).padStart(8, "0"); }

const api = { LINES, tr, allSpoken, clipId, SPLIT };
if (typeof module !== "undefined" && module.exports) module.exports = api; else root.KIMMY_SPEECH = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
