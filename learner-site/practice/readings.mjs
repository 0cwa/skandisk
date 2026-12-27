// One paragraph per message. The first option is supported by the text.
// The model is one possible reply. Only the reader assesses their own writing.
export const readings = {
  invitation: {
    paragraphs: [
      'Maja — Hej, Nora! Har du tid i dag? Vi kan drikke kaffe i parken. Jeg har en time.',
      'Nora — I dag jobber jeg. Kan jeg komme i morgen? Jeg kan bringe kake.',
      'Maja — Ja! I morgen er jeg hjemme. Vi kan drikke kaffe hos mig i stedet. Jeg har kaffe og kake. Har du te?',
    ],
    model: 'Ja, jeg kommer i morgen. Jeg kan bringe te!',
    en: {
      title: 'Coffee plans',
      lead: 'Maja invites Nora for coffee. Follow their messages to see how the plan changes.',
      questions: [
        {
          prompt: 'Which plan fits Nora’s question and Maja’s reply?',
          options: ['Tomorrow at Maja’s place', 'Today at Maja’s place', 'Tomorrow in the park'],
          why: 'Nora works today and asks to come «i morgen», tomorrow. Maja says yes. With «hos mig i stedet» she moves coffee from the park to her home.',
          cue: 'Find the day Nora suggests. Who says «hos mig» (at my place)?',
        },
        {
          prompt: 'Which offer adds something new to what Maja already has?',
          options: ['Tea instead of cake', 'Cake instead of tea', 'Coffee instead of cake'],
          why: 'Nora offers cake. Maja already has «kaffe og kake» and asks «Har du te?» to find out if Nora has tea.',
          cue: 'Look for the two things after «Jeg har» in Maja’s last message.',
        },
      ],
      reply: 'Reply as Nora. Confirm the day and offer to bring the drink Maja asks about.',
      criteria: ['I said I’d come tomorrow.', 'I offered to bring tea.'],
    },
    sv: {
      title: 'När ska vi fika?',
      lead: 'Maja bjuder Nora på kaffe. Läs vad de skriver till varandra och se hur planerna ändras.',
      questions: [
        {
          prompt: 'När och var kan Nora och Maja fika tillsammans?',
          options: ['I morgon hemma hos Maja', 'I dag hemma hos Maja', 'I morgon i parken'],
          why: 'Nora jobbar i dag och frågar om hon kan komma i morgon. Maja svarar ja och föreslår «hos mig i stedet», alltså hemma hos henne i stället för i parken.',
          cue: 'Vilken dag föreslår Nora? Vem är det som skriver «hos mig»?',
        },
        {
          prompt: 'Vad kan Nora erbjuda sig att ta med utöver det Maja redan har?',
          options: ['Te i stället för en kaka', 'En kaka i stället för te', 'Kaffe i stället för en kaka'],
          why: 'Nora erbjuder sig att ta med en kaka. Maja har redan «kaffe og kake» och undrar om Nora har te.',
          cue: 'Leta efter två saker som står efter «Jeg har» i Majas sista meddelande.',
        },
      ],
      reply: 'Svara som Nora. Skriv vilken dag du kommer och erbjud dig att ta med det Maja frågar efter.',
      criteria: ['Jag skrev att jag kommer i morgon.', 'Jag erbjöd mig att ta med te.'],
    },
    da: {
      title: 'En aftale om kaffe',
      lead: 'Maja inviterer Nora på kaffe. Læs deres beskeder, og se hvordan aftalen ændrer sig.',
      questions: [
        {
          prompt: 'Hvilken aftale passer både Nora og Maja?',
          options: ['I morgen hjemme hos Maja', 'I dag hjemme hos Maja', 'I morgen i parken'],
          why: 'Nora arbejder i dag og spørger om hun kan komme i morgen. Maja siger ja. Med «hos mig i stedet» flytter hun aftalen fra parken hjem til sig selv.',
          cue: 'Hvilken dag foreslår Nora? Hvem skriver «hos mig»?',
        },
        {
          prompt: 'Hvad kan Nora tilbyde at tage med ud over det Maja allerede har?',
          options: ['Te i stedet for kage', 'Kage i stedet for te', 'Kaffe i stedet for kage'],
          why: 'Nora tilbyder at tage kage med. Maja har allerede «kaffe og kake» og spørger om Nora har te.',
          cue: 'Find de to ting der står efter «Jeg har» i Majas sidste besked.',
        },
      ],
      reply: 'Svar som Nora. Skriv hvilken dag du kommer, og tilbyd at tage det med som Maja spørger efter.',
      criteria: ['Jeg skrev at jeg kommer i morgen.', 'Jeg tilbød at tage te med.'],
    },
    nb: {
      title: 'En kaffeavtale',
      lead: 'Maja inviterer Nora på kaffe. Les meldingene og se hvordan planene endrer seg.',
      questions: [
        {
          prompt: 'Når og hvor passer det for begge å drikke kaffe?',
          options: ['I morgen hjemme hos Maja', 'I dag hjemme hos Maja', 'I morgen i parken'],
          why: 'Nora jobber i dag og spør om hun kan komme i morgen. Maja sier ja og foreslår «hos mig i stedet», altså hjemme hos henne i stedet for i parken.',
          cue: 'Hvilken dag foreslår Nora? Legg merke til hvem som skriver «hos mig».',
        },
        {
          prompt: 'Hva kan Nora tilby å ta med i tillegg til det Maja allerede har?',
          options: ['Te i stedet for kake', 'Kake i stedet for te', 'Kaffe i stedet for kake'],
          why: 'Nora tilbyr seg å ta med kake. Maja har allerede «kaffe og kake» og lurer på om Nora har te.',
          cue: 'Finn de to tingene som står etter «Jeg har» i den siste meldingen fra Maja.',
        },
      ],
      reply: 'Svar som Nora. Skriv hvilken dag du kommer, og tilby å ta med det Maja spør etter.',
      criteria: ['Jeg skrev at jeg kommer i morgen.', 'Jeg tilbød meg å ta med te.'],
    },
    project: {
      title: 'Når har du tid til kaffe?',
      lead: 'Maja inviterer Nora på kaffe. Les hvad de skriver om tid og sted.',
      questions: [
        {
          prompt: 'Når og hvor kan de drikke kaffe sammen?',
          options: ['Hos Maja i morgen', 'Hos Maja i dag', 'I parken i morgen'],
          why: 'Nora jobber i dag. Hun vil komme i morgen, og Maja svarer ja. Med «hos mig i stedet» inviterer Maja Nora hjem til sig.',
          cue: 'Hvilken dag foreslår Nora? Hvem skriver «hos mig»?',
        },
        {
          prompt: 'Hvad kan Nora ta med i tillegg til det Maja allerede har?',
          options: ['Te i stedet for kake', 'Kake i stedet for te', 'Kaffe i stedet for kake'],
          why: 'Nora vil bringe kake. Men Maja har både «kaffe og kake». Hun spørger om Nora har te.',
          cue: 'Les den siste meldingen. Hvilke to ting nevner Maja efter «Jeg har»?',
        },
      ],
      reply: 'Du er Nora. Skriv når du kommer, og tilbyd at bringe det Maja spørger efter.',
      criteria: ['Jeg skrev at jeg kommer i morgen.', 'Jeg tilbød at ta med te.'],
    },
  },
  cups: {
    paragraphs: [
      'Oskar — Vi vil ha to kopper kaffe og en kopp te, takk. Jeg vil ha kaffe med melk. Vil du også ha melk, Silje?',
      'Silje — Nej, jeg vil ha kaffe uten melk. Og du, Lars?',
      'Lars — Te med melk, takk.',
      'Alva — Her er kopperne. I den røde koppen er det kaffe med melk. I den blå koppen er det te uten melk. I den gule koppen er det kaffe uten melk.',
    ],
    model: 'Den blå koppen er min. Kan jeg få melk, takk?',
    en: {
      title: 'Three cups at one table',
      lead: 'Three friends place an order. Alva brings the drinks. Has everyone got what they asked for?',
      questions: [
        {
          prompt: 'Which cups are ready for Oskar and Silje, in that order?',
          options: ['Red, then yellow', 'Yellow, then red', 'Red, then blue'],
          why: 'Both want coffee. Oskar’s «med melk» means with milk, so he gets the red cup. Silje’s «uten melk» means without milk, so she gets the yellow one.',
          cue: 'Check the drink first. Then look for «med» (with) or «uten» (without).',
        },
        {
          prompt: 'How can Alva complete Lars’s order?',
          options: ['Add milk to the blue cup.', 'Add milk to the yellow cup.', 'Fill the blue cup with coffee and milk.'],
          why: 'Lars orders «Te med melk». The blue cup holds «te uten melk», so the tea is right but the milk is missing.',
          cue: 'Find the cup with tea. Compare its contents with everything Lars asks for.',
        },
      ],
      reply: 'Reply as Lars. Tell Alva which cup is yours and politely ask for what’s missing.',
      criteria: ['I identified the blue cup as mine.', 'I asked politely for milk.'],
    },
    sv: {
      title: 'Tre koppar på bordet',
      lead: 'Tre vänner beställer på kafé. Alva kommer med kopparna. Har alla fått det de bad om?',
      questions: [
        {
          prompt: 'Vilken kopp ska Oskar ha och vilken ska Silje ha?',
          options: ['Den röda till Oskar och den gula till Silje', 'Den gula till Oskar och den röda till Silje', 'Den röda till Oskar och den blå till Silje'],
          why: 'Båda vill ha kaffe. Oskar vill ha det «med melk», som i den röda koppen. Silje vill ha det «uten melk», alltså utan mjölk, som i den gula.',
          cue: 'Leta först upp kaffekopparna. Vem vill ha mjölk och vem säger «Nej»?',
        },
        {
          prompt: 'Vad behöver Alva göra för att Lars ska få det han beställde?',
          options: ['Hälla mjölk i den blå koppen.', 'Hälla mjölk i den gula koppen.', 'Fylla den blå koppen med kaffe och mjölk.'],
          why: 'Lars beställer «Te med melk». I den blå koppen är det «te uten melk». Det är bara mjölken som saknas.',
          cue: 'Hitta koppen med te och läs hela beställningen från Lars en gång till.',
        },
      ],
      reply: 'Svara som Lars. Tala om för Alva vilken kopp som är din och be artigt om det som saknas.',
      criteria: ['Jag skrev att den blå koppen är min.', 'Jag bad artigt om mjölk.'],
    },
    da: {
      title: 'Tre kopper på bordet',
      lead: 'Tre venner bestiller kaffe og te. Alva kommer med kopperne. Har alle fået det de bad om?',
      questions: [
        {
          prompt: 'Hvilken kop skal Oskar have, og hvilken skal Silje have?',
          options: ['Den røde til Oskar og den gule til Silje', 'Den gule til Oskar og den røde til Silje', 'Den røde til Oskar og den blå til Silje'],
          why: 'Begge vil have kaffe. Oskar vil have den «med melk» som i den røde kop. Silje vil have den «uten melk», altså uden mælk, som i den gule.',
          cue: 'Find først de to kopper kaffe. Hvem vil have mælk, og hvem svarer «Nej»?',
        },
        {
          prompt: 'Hvad skal Alva gøre for at Lars får det han bestilte?',
          options: ['Hælde mælk i den blå kop.', 'Hælde mælk i den gule kop.', 'Fylde den blå kop med kaffe og mælk.'],
          why: 'Lars bestiller «Te med melk». I den blå kop er der «te uten melk». Det er kun mælken der mangler.',
          cue: 'Find koppen med te, og læs hele bestillingen fra Lars igen.',
        },
      ],
      reply: 'Svar som Lars. Fortæl Alva hvilken kop der er din, og bed pænt om det der mangler.',
      criteria: ['Jeg skrev at den blå kop er min.', 'Jeg bad pænt om mælk.'],
    },
    nb: {
      title: 'Tre kopper på bordet',
      lead: 'Tre venner bestiller kaffe og te. Alva kommer med koppene. Har alle fått det de ba om?',
      questions: [
        {
          prompt: 'Hvilken kopp skal Oskar ha, og hvilken skal Silje ha?',
          options: ['Den røde til Oskar og den gule til Silje', 'Den gule til Oskar og den røde til Silje', 'Den røde til Oskar og den blå til Silje'],
          why: 'Begge vil ha kaffe. Oskar ber om «kaffe med melk», som i den røde koppen. Silje vil ha «kaffe uten melk», som i den gule.',
          cue: 'Finn de to koppene med kaffe. Hvem vil ha melk, og hvem takker nei?',
        },
        {
          prompt: 'Hva må Alva gjøre for at Lars skal få det han bestilte?',
          options: ['Helle melk i den blå koppen.', 'Helle melk i den gule koppen.', 'Fylle den blå koppen med kaffe og melk.'],
          why: 'Lars bestiller «Te med melk». I den blå koppen er det «te uten melk». Det er bare melken som mangler.',
          cue: 'Finn koppen med te og sammenlign innholdet med hele bestillingen til Lars.',
        },
      ],
      reply: 'Svar som Lars. Fortell Alva hvilken kopp som er din, og be høflig om det som mangler.',
      criteria: ['Jeg skrev at den blå koppen er min.', 'Jeg ba høflig om melk.'],
    },
    project: {
      title: 'Tre kopper ved samme bord',
      lead: 'Tre venner vil ha kaffe og te. Alva kommer med kopperne. Får alle det de bad om?',
      questions: [
        {
          prompt: 'Hvilken kopp er til Oskar, og hvilken er til Silje?',
          options: ['Først den røde, så den gule', 'Først den gule, så den røde', 'Først den røde, så den blå'],
          why: 'Begge vil ha kaffe. I den røde koppen er det «kaffe med melk» til Oskar. Silje vil ha «kaffe uten melk». Det får hun i den gule koppen.',
          cue: 'Finn de to kopperne med kaffe. Hvem svarer «Nej» når Oskar spørger om melk?',
        },
        {
          prompt: 'Hvad må Alva gøre for at Lars skal få det han bad om?',
          options: ['Helle melk i den blå koppen.', 'Helle melk i den gule koppen.', 'Fylle den blå koppen med kaffe og melk.'],
          why: 'Lars vil ha «Te med melk». I den blå koppen er det «te uten melk». Bare melken mangler.',
          cue: 'Les hvad Lars bestiller. Hvad er det i koppen med te?',
        },
      ],
      reply: 'Du er Lars. Fortell Alva hvilken kopp som er din. Be om det som mangler, og takk.',
      criteria: ['Jeg skrev at den blå koppen er min.', 'Jeg bad om melk og takket.'],
    },
  },
  pickup: {
    paragraphs: [
      'Ida — Hej, Emil! Min søster Sara og jeg kommer med toget fra Oslo i dag. Kan du hente os ved stationen?',
      'Emil — Ja. Jeg kører en rød bil. Jeg venter ved den store døren, foran stationen.',
      'Ida — Nu er vi her. Sara står ved den store døren. Jeg står ved en rød bil foran stationen. Hvorfor ser jeg dig ikke?',
      'Emil — Jeg kan ikke vente der. Nu er min bil bak stationen. Her er et hotell og en liten park. Jeg venter ved hotellet. Kan ni gå til mig sammen?',
    ],
    model: 'Jeg henter Sara ved døren. Vi går til hotellet sammen.',
    en: {
      title: 'The red car',
      lead: 'Emil is picking Ida and Sara up from the station. Help the sisters find him.',
      questions: [
        {
          prompt: 'Why can’t the red car next to Ida be Emil’s?',
          options: [
            'Ida is in front of the station. Emil’s car is now behind it.',
            'Ida is behind the station. Emil’s car is now in front.',
            'Both cars are in front of the station. Only the one by Ida is red.',
          ],
          why: 'The colour matches, but Ida is «foran stationen», out front. Emil writes «Nu er min bil bak stationen». His car is now behind the station.',
          cue: 'Compare «foran» and «bak». Look for «Nu» (now) in Emil’s update.',
        },
        {
          prompt: 'Which plan follows Emil’s last request?',
          options: [
            'Join Sara at the big door and walk to the hotel together.',
            'Walk to the hotel alone while Sara waits at the big door.',
            'Join Sara at the big door and walk to the park together.',
          ],
          why: 'Sara is at the big door. Emil asks both sisters to come «sammen», together. He’s waiting «ved hotellet», by the hotel. The park is another landmark.',
          cue: '«Ni» addresses more than one person. Who says «til mig» (to me), and where is he waiting?',
        },
      ],
      reply: 'Reply as Ida. Tell Emil who you’ll pick up and where the two of you will go together.',
      criteria: ['I said I’d pick up Sara.', 'I said we’d walk to the hotel together.'],
    },
    sv: {
      title: 'Den röda bilen',
      lead: 'Emil ska hämta Ida och Sara vid stationen. Hjälp systrarna att hitta honom.',
      questions: [
        {
          prompt: 'Hur vet Ida att det inte är Emils bil hon står vid?',
          options: [
            'Ida står framför stationen. Emils bil står nu bakom den.',
            'Ida står bakom stationen. Emils bil står nu framför den.',
            'Båda bilarna står framför stationen. Bara bilen vid Ida är röd.',
          ],
          why: 'Färgen stämmer, men Ida står «foran stationen», alltså på framsidan. Emil skriver «Nu er min bil bak stationen». Hans bil står nu på baksidan.',
          cue: 'Jämför «foran» och «bak». Leta efter «Nu» i Emils sista meddelande.',
        },
        {
          prompt: 'Vad kan Ida göra för att följa Emils sista uppmaning?',
          options: [
            'Hämta Sara vid den stora dörren och gå med henne till hotellet.',
            'Gå ensam till hotellet medan Sara väntar vid den stora dörren.',
            'Hämta Sara vid den stora dörren och gå med henne till parken.',
          ],
          why: 'Sara står vid den stora dörren. Emil ber systrarna komma «sammen», alltså tillsammans. Parken ligger också i närheten, men han väntar «ved hotellet».',
          cue: 'Emil skriver «ni» till båda systrarna. Vem menar han med «mig» och var väntar han?',
        },
      ],
      reply: 'Svara som Ida. Berätta för Emil vem du ska hämta och vart ni sedan går tillsammans.',
      criteria: ['Jag skrev att jag hämtar Sara.', 'Jag skrev att vi går till hotellet tillsammans.'],
    },
    da: {
      title: 'Den røde bil',
      lead: 'Emil skal hente Ida og Sara ved stationen. Hjælp søstrene med at finde ham.',
      questions: [
        {
          prompt: 'Hvordan kan Ida vide at hun står ved den forkerte bil?',
          options: [
            'Ida står foran stationen. Emils bil holder nu bag stationen.',
            'Ida står bag stationen. Emils bil holder nu foran stationen.',
            'Begge biler holder foran stationen. Kun bilen ved Ida er rød.',
          ],
          why: 'Farven passer, men Ida står «foran stationen». Emil skriver «Nu er min bil bak stationen». Hans bil holder nu bag stationen.',
          cue: 'Sammenlign «foran» og «bak». Find «Nu» i den sidste besked fra Emil.',
        },
        {
          prompt: 'Hvordan kan Ida gøre som Emil beder om i sin sidste besked?',
          options: [
            'Hente Sara ved den store dør og gå med hende hen til hotellet.',
            'Gå alene hen til hotellet mens Sara venter ved den store dør.',
            'Hente Sara ved den store dør og gå med hende hen til parken.',
          ],
          why: 'Sara står ved den store dør. Emil beder søstrene om at gå «sammen». Han venter «ved hotellet». Parken er også i nærheden.',
          cue: '«Ni» betyder her det samme som dansk I. Hvem er «mig», og hvor venter han?',
        },
      ],
      reply: 'Svar som Ida. Fortæl Emil hvem du henter, og hvor I går hen sammen.',
      criteria: ['Jeg skrev at jeg henter Sara.', 'Jeg skrev at vi går hen til hotellet sammen.'],
    },
    nb: {
      title: 'Den røde bilen',
      lead: 'Emil skal hente Ida og Sara på stasjonen. Hjelp søstrene med å finne ham.',
      questions: [
        {
          prompt: 'Hvordan vet Ida at hun står ved feil bil?',
          options: [
            'Ida står foran stasjonen. Bilen til Emil står nå bak stasjonen.',
            'Ida står bak stasjonen. Bilen til Emil står nå foran stasjonen.',
            'Begge bilene står foran stasjonen. Bare bilen ved Ida er rød.',
          ],
          why: 'Fargen stemmer, men Ida står «foran stationen». Emil skriver «Nu er min bil bak stationen». Bilen hans står nå på baksiden.',
          cue: 'Sammenlign «foran» og «bak». Finn «Nu» i den siste meldingen fra Emil.',
        },
        {
          prompt: 'Hvordan kan Ida gjøre det Emil ber om i den siste meldingen?',
          options: [
            'Hente Sara ved den store døren og gå sammen med henne til hotellet.',
            'Gå alene til hotellet mens Sara venter ved den store døren.',
            'Hente Sara ved den store døren og gå sammen med henne til parken.',
          ],
          why: 'Sara står ved den store døren. Emil ber søstrene komme «sammen». Han venter «ved hotellet». Parken ligger også i nærheten.',
          cue: '«Ni» betyr her det samme som dere på bokmål. Hvem mener Emil med «mig», og hvor venter han?',
        },
      ],
      reply: 'Svar som Ida. Fortell Emil hvem du henter, og hvor dere skal gå sammen.',
      criteria: ['Jeg skrev at jeg henter Sara.', 'Jeg skrev at vi går til hotellet sammen.'],
    },
    project: {
      title: 'Den røde bilen',
      lead: 'Emil skal hente Ida og Sara ved stationen. Kan du hjelpe dem med at finne ham?',
      questions: [
        {
          prompt: 'Hvorfor kan den røde bilen ved Ida ikke være bilen til Emil?',
          options: [
            'Ida står foran stationen. Nu er bilen til Emil bak stationen.',
            'Ida står bak stationen. Nu er bilen til Emil foran stationen.',
            'Begge bilerne er foran stationen. Bare bilen ved Ida er rød.',
          ],
          why: 'Begge bilerne er røde. Ida står «foran stationen», men Emil skriver «Nu er min bil bak stationen». Bilerne er på hver sin side.',
          cue: 'Se efter «foran» og «bak». Hvor er bilen når Emil skriver «Nu»?',
        },
        {
          prompt: 'Hvordan kan Ida gøre det Emil ber om i den siste meldingen?',
          options: [
            'Hente Sara ved den store døren og gå sammen med henne til hotellet.',
            'Gå alene til hotellet mens Sara venter ved den store døren.',
            'Hente Sara ved den store døren og gå sammen med henne til parken.',
          ],
          why: 'Sara står ved døren. Emil ber dem gå «sammen» til ham. Både parken og hotellet er bak stationen, men Emil venter «ved hotellet».',
          cue: 'Emil skriver «ni» til både Ida og Sara. Hvem er «mig»? Hvor venter han?',
        },
      ],
      reply: 'Du er Ida. Skriv til Emil hvem du henter, og hvor ni går sammen.',
      criteria: ['Jeg skrev at jeg henter Sara.', 'Jeg skrev at vi går til hotellet sammen.'],
    },
  },
  library: {
    paragraphs: [
      'Ester — I går lånte jeg to bøker på biblioteket, en stor bok om Oslo og en liten bok om tog. Nu finner jeg bare boken om Oslo. Amir, tok du den lille boken?',
      'Amir — Jeg tok en liten bok, men den var min. Den er om en hund. Din bok om tog var på bordet ved vinduet.',
      'Signe — Efter lunch fant jeg en liten bok på bordet ved vinduet. Jeg trodde at den var din, Amir. Jeg la den i den blå vesken.',
      'Ester — Min veske er rød. Hvem har den blå vesken?',
      'Amir — Den er min. Nu ser jeg to små bøker i min veske! Jeg går til biblioteket i morgen. Kan du komme?',
    ],
    model: 'Ja, jeg kommer til biblioteket i morgen. Kan du bringe boken om tog? Jeg bringer boken om Oslo.',
    en: {
      title: 'One book too many',
      lead: 'Ester can only find one of her two library books. Follow the three friends’ messages after lunch.',
      questions: [
        {
          prompt: 'How did Amir most likely end up with two small books?',
          options: [
            'He took his own book and Signe put another in his bag.',
            'He took both small books and Signe took the big one.',
            'He took Ester’s book and Signe put his own book in his bag.',
          ],
          why: 'Amir says the book he took was his. Signe found a book «på bordet ved vinduet», on the table by the window, where Amir saw Ester’s. She put it in the blue bag, which Amir says is his.',
          cue: 'Follow «den» (it) through Signe’s message. Who else mentions the same table?',
        },
        {
          prompt: 'Which book should Ester bring to the library, and which should Amir bring?',
          options: [
            'Ester brings the Oslo book and Amir brings the train book.',
            'Ester brings the Oslo book and Amir brings the dog book.',
            'Ester brings the train book and Amir brings the Oslo book.',
          ],
          why: 'Ester still has «boken om Oslo». Her other library book is about trains. The small book «om en hund», about a dog, belongs to Amir.',
          cue: 'Find the two subjects in Ester’s first message. Which book can she still find?',
        },
      ],
      reply: 'Reply as Ester. Confirm when and where you’ll meet. Ask Amir to bring the right book and tell him which one you’ll bring.',
      criteria: ['I agreed to meet at the library tomorrow.', 'I asked Amir to bring the train book.', 'I said I’d bring the Oslo book.'],
    },
    sv: {
      title: 'En bok för mycket',
      lead: 'Ester har lånat två böcker men hittar bara den ena. Läs vad vännerna skriver till varandra efter lunch.',
      questions: [
        {
          prompt: 'Vilken förklaring till de två små böckerna i Amirs väska är mest trolig?',
          options: [
            'Han tog sin egen bok och Signe lade en annan i hans väska.',
            'Han tog båda de små böckerna och Signe tog den stora.',
            'Han tog Esters bok och Signe lade hans egen bok i väskan.',
          ],
          why: 'Amir tog sin egen bok. Signe hittade en bok «på bordet ved vinduet», på bordet vid fönstret där Amir hade sett Esters bok. Hon lade den i den blå väskan, som tillhör Amir.',
          cue: 'Vad syftar «den» på i Signes meddelande? Vem mer nämner samma bord?',
        },
        {
          prompt: 'Vad ska Ester och Amir ta med sig för att få ihop båda biblioteksböckerna?',
          options: [
            'Ester tar med boken om Oslo och Amir boken om tåg.',
            'Ester tar med boken om Oslo och Amir boken om hunden.',
            'Ester tar med boken om tåg och Amir boken om Oslo.',
          ],
          why: 'Ester har kvar «boken om Oslo». Den andra boken hon lånade handlar om tåg. Boken «om en hund» är Amirs egen.',
          cue: 'Läs Esters första meddelande igen. Vad handlar böckerna om? Vilken har hon kvar?',
        },
      ],
      reply: 'Svara som Ester. Bekräfta när och var ni ska ses. Be Amir ta med rätt bok och berätta vilken du själv tar med.',
      criteria: ['Jag skrev att vi ses på biblioteket i morgon.', 'Jag bad Amir ta med boken om tåg.', 'Jag skrev att jag tar med boken om Oslo.'],
    },
    da: {
      title: 'En bog for meget',
      lead: 'Ester har lånt to bøger, men kan kun finde den ene. Læs hvad vennerne skriver efter frokost.',
      questions: [
        {
          prompt: 'Hvordan er de to små bøger sandsynligvis havnet i Amirs taske?',
          options: [
            'Han tog sin egen bog, og Signe lagde en anden i hans taske.',
            'Han tog begge de små bøger, og Signe tog den store.',
            'Han tog Esters bog, og Signe lagde hans egen bog i tasken.',
          ],
          why: 'Amir tog sin egen bog. Signe fandt en bog «på bordet ved vinduet» hvor Amir havde set Esters bog. Hun lagde den i «den blå vesken», den blå taske som tilhører Amir.',
          cue: 'Hvad henviser «den» til i Signes besked? Hvem nævner det samme bord?',
        },
        {
          prompt: 'Hvad skal Ester og Amir hver især tage med for at samle de to bøger fra biblioteket?',
          options: [
            'Ester tager bogen om Oslo med og Amir bogen om tog.',
            'Ester tager bogen om Oslo med og Amir bogen om hunden.',
            'Ester tager bogen om tog med og Amir bogen om Oslo.',
          ],
          why: 'Ester har stadig «boken om Oslo». Den anden bog hun lånte, handler om tog. Bogen «om en hund» er Amirs egen.',
          cue: 'Læs Esters første besked igen. Hvad handler bøgerne om, og hvilken har hun stadig?',
        },
      ],
      reply: 'Svar som Ester. Bekræft hvor og hvornår I skal mødes. Bed Amir tage den rigtige bog med, og skriv hvilken du selv tager med.',
      criteria: ['Jeg skrev at vi mødes på biblioteket i morgen.', 'Jeg bad Amir tage bogen om tog med.', 'Jeg skrev at jeg tager bogen om Oslo med.'],
    },
    nb: {
      title: 'En bok for mye',
      lead: 'Ester har lånt to bøker, men finner bare den ene. Les hva vennene skriver til hverandre etter lunsj.',
      questions: [
        {
          prompt: 'Hvordan havnet de to små bøkene mest sannsynlig i vesken til Amir?',
          options: [
            'Han tok sin egen bok, og Signe la en annen i vesken hans.',
            'Han tok begge de små bøkene, og Signe tok den store.',
            'Han tok boken til Ester, og Signe la hans egen bok i vesken.',
          ],
          why: 'Amir tok sin egen bok. Signe fant en bok «på bordet ved vinduet», der Amir hadde sett boken til Ester. Hun la den i den blå vesken. Amir sier at den vesken er hans.',
          cue: 'Hva viser «den» til i meldingen fra Signe? Hvem andre nevner det samme bordet?',
        },
        {
          prompt: 'Hva skal Ester og Amir ta med for å få samlet begge bøkene fra biblioteket?',
          options: [
            'Ester tar med boken om Oslo og Amir boken om tog.',
            'Ester tar med boken om Oslo og Amir boken om hunden.',
            'Ester tar med boken om tog og Amir boken om Oslo.',
          ],
          why: 'Ester har fortsatt «boken om Oslo». Den andre boken hun lånte, handler om tog. Boken «om en hund» tilhører Amir.',
          cue: 'Les den første meldingen fra Ester. Hvilke bøker lånte hun, og hvilken finner hun fortsatt?',
        },
      ],
      reply: 'Svar som Ester. Bekreft hvor og når dere skal møtes. Be Amir ta med riktig bok, og skriv hvilken du tar med selv.',
      criteria: ['Jeg skrev at vi møtes på biblioteket i morgen.', 'Jeg ba Amir ta med boken om tog.', 'Jeg skrev at jeg tar med boken om Oslo.'],
    },
    project: {
      title: 'En bok for meget',
      lead: 'Ester leter efter en av de to bøkerne hun lånte. Hvad vet Amir og Signe om den?',
      questions: [
        {
          prompt: 'Amir har to små bøker i sin veske. Hvilken forklaring passer best?',
          options: [
            'Han tok sin egen bok, og Signe la en annen i hans veske.',
            'Han tok begge de små bøkerne, og Signe tok den store.',
            'Han tok boken til Ester, og Signe la hans egen bok i vesken.',
          ],
          why: 'Amir tok sin egen bok. Signe fant en bok «på bordet ved vinduet», der Amir hadde sett boken til Ester. Hun la den i den blå vesken, og Amir siger at vesken er hans.',
          cue: 'Hvilken bok mener Signe med «den»? Hvem skriver om det samme bordet?',
        },
        {
          prompt: 'Hvilken bok skal Ester ta med til biblioteket, og hvilken må hun be Amir om?',
          options: [
            'Ester tar med boken om Oslo og Amir boken om tog.',
            'Ester tar med boken om Oslo og Amir boken om hunden.',
            'Ester tar med boken om tog og Amir boken om Oslo.',
          ],
          why: 'Ester har fortsatt «boken om Oslo». Den andre boken hun lånte, er om tog. Boken «om en hund» tilhører Amir.',
          cue: 'Les den første meldingen. Hvilke to bøker lånte Ester? Hvilken finner hun nu?',
        },
      ],
      reply: 'Du er Ester. Svar Amir med tid og sted. Be ham ta med den riktige boken, og skriv hvilken du selv tar med.',
      criteria: ['Jeg skrev at jeg kommer til biblioteket i morgen.', 'Jeg bad Amir ta med boken om tog.', 'Jeg skrev at jeg tar med boken om Oslo.'],
    },
  },
};
