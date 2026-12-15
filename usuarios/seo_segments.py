SEGMENTS = {
    'barbearia': {
        'label': 'Barbearias',
        'title': 'Agenda online para barbearias',
        'description': 'Organize cortes e barbas por profissional, divulgue horários disponíveis e receba reservas online na sua barbearia com o Tá Combinado.',
        'intro': 'Quando o cliente quer marcar corte e barba, a barbearia pode mostrar pelo mesmo link quem atende, quais serviços oferece e quais horários ainda estão livres.',
        'benefits': [
            ('Reserve o tempo certo na cadeira', 'Cadastre corte, barba e o combo como serviços com preços e durações próprios. Assim, a reserva ocupa o intervalo definido para cada atendimento.'),
            ('Organize a agenda de cada barbeiro', 'Associe os serviços a quem os realiza e ajuste os períodos de trabalho de cada pessoa. O cliente escolhe o profissional e um horário disponível.'),
            ('Divulgue a agenda no balcão', 'Exponha o QR Code da loja para que quem já passou pela barbearia consiga marcar o próximo corte pelo celular.'),
        ],
    },
    'salao-de-beleza': {
        'label': 'Salões de beleza',
        'title': 'Agenda online para salões de beleza',
        'description': 'Organize serviços de beleza com durações diferentes, mostre a equipe e receba reservas para o seu salão na página do Tá Combinado.',
        'intro': 'Uma escova rápida e uma coloração longa pedem horários diferentes. Com o Tá Combinado, o salão apresenta os serviços e permite que cada cliente reserve com quem os realiza.',
        'benefits': [
            ('Mostre as opções antes da reserva', 'Publique serviços como escova, penteado ou manicure com preço e duração definidos. O cliente confere as opções no catálogo do salão.'),
            ('Distribua os horários por especialidade', 'Vincule os serviços aos profissionais e configure os períodos individuais. A equipe pode consultar as reservas do dia no painel.'),
            ('Compartilhe a página do salão', 'Adicione o link da loja à bio das redes sociais e envie-o quando alguém perguntar pelos próximos horários. A reserva pode ser feita sem criar conta.'),
        ],
    },
    'podologia': {
        'label': 'Podólogos',
        'title': 'Agenda online para podólogos',
        'description': 'Disponibilize horários de podologia, organize a duração de cada atendimento e configure lembretes pelo WhatsApp com o Tá Combinado.',
        'intro': 'Quem precisa organizar a próxima visita pode consultar os horários publicados pelo podólogo e reservar pelo celular, mesmo fora do expediente.',
        'benefits': [
            ('Planeje o tempo entre atendimentos', 'Defina a duração dos serviços no catálogo e configure períodos e intervalos para acomodar a preparação do espaço.'),
            ('Facilite a marcação da próxima visita', 'Compartilhe o endereço da sua página ao final do atendimento. O cliente pode escolher outra data conforme os horários disponíveis.'),
            ('Envie lembretes de horário', 'Conecte o WhatsApp da loja e configure a antecedência do lembrete para avisar o cliente antes da visita.'),
        ],
    },
    'dentistas': {
        'label': 'Dentistas',
        'title': 'Agenda online para dentistas',
        'description': 'Organize os horários da equipe do consultório e ofereça reserva online para atendimentos selecionados com o Tá Combinado.',
        'intro': 'O consultório pode publicar horários de atendimentos selecionados e enviar um link para quem precisa marcar. A equipe acompanha as reservas na agenda diária.',
        'benefits': [
            ('Escolha quais horários oferecer', 'Configure períodos e intervalos por profissional para publicar somente as janelas disponíveis para reservas no site.'),
            ('Organize os tipos de agendamento', 'Associe os atendimentos do catálogo aos profissionais responsáveis e defina as respectivas durações, como em uma avaliação inicial.'),
            ('Use o WhatsApp para lembrar a visita', 'Com o número do consultório conectado, configure a mensagem e a antecedência do lembrete. Na reserva, a pessoa informa nome e WhatsApp.'),
        ],
    },
    'estetica': {
        'label': 'Clínicas de estética',
        'title': 'Agenda online para clínicas de estética',
        'description': 'Apresente os serviços da sua clínica de estética, organize horários por profissional e receba agendamentos online com o Tá Combinado.',
        'intro': 'Quem conhece a clínica pelas redes sociais pode abrir o catálogo, conferir preços e reservar um horário com a profissional que oferece o serviço.',
        'benefits': [
            ('Apresente seus serviços em um só lugar', 'Divulgue opções como limpeza de pele e design de sobrancelhas na página da clínica, com os preços e durações configurados pela equipe.'),
            ('Planeje o tempo de cada sessão', 'Configure durações diferentes para os serviços e inclua intervalos nos períodos de atendimento quando precisar preparar o espaço.'),
            ('Consulte os agendamentos do dia', 'Acompanhe no painel as reservas por profissional e divulgue a página da clínica por link ou QR Code.'),
        ],
    },
    'autonomos': {
        'label': 'Profissionais autônomos',
        'title': 'Agenda online para profissionais autônomos',
        'description': 'Divulgue seus serviços com um link próprio, controle os horários que oferece e receba reservas online como profissional autônomo.',
        'intro': 'Quem atende por conta própria pode compartilhar os horários disponíveis sem interromper um serviço em andamento para responder a cada pedido de agendamento.',
        'benefits': [
            ('Publique apenas os períodos em que atende', 'Configure dias, janelas e intervalos na agenda para conciliar as reservas com outras atividades da semana.'),
            ('Dê um endereço aos seus serviços', 'Crie um catálogo com nome, preço e duração de cada opção. Compartilhe a página no perfil profissional ou em uma mensagem.'),
            ('Organize os atendimentos mesmo sem equipe', 'Consulte as reservas na agenda diária e, se conectar seu WhatsApp, configure lembretes automáticos para os clientes.'),
        ],
    },
}


NICHE_PAGES = {
    'sistema-de-agendamento-para-barbearia': {
        **SEGMENTS['barbearia'],
        'title': 'Sistema de agendamento online para barbearias',
        'label': 'Sistema de agendamento para barbearia',
    },
    'agenda-online-para-barbeiros': {
        'label': 'Agenda online para barbeiros',
        'title': 'Agenda online para barbeiros',
        'description': 'Publique seus horários de corte e barba e receba reservas pelo seu link, mesmo enquanto atende, com a agenda online do Tá Combinado.',
        'intro': 'Quem trabalha na cadeira pode compartilhar uma agenda própria e deixar o cliente escolher o próximo horário enquanto o corte atual segue.',
        'benefits': [
            ('Monte sua semana', 'Configure os dias de atendimento e reserve intervalos para almoço, deslocamento ou compromissos pessoais.'),
            ('Compartilhe seu link individual', 'Envie sua página na conversa ou coloque o link na bio para que o cliente encontre seus serviços e horários.'),
            ('Prepare o próximo atendimento', 'Consulte os horários do dia e confira o serviço escolhido antes de o cliente chegar.'),
        ],
    },
    'software-para-barbearia': {
        'label': 'Software para barbearia',
        'title': 'Software para barbearia',
        'description': 'Gerencie equipe, catálogo de cortes, preços e reservas em um painel para barbearias, com página pública e lembretes pelo WhatsApp.',
        'intro': 'Quem administra várias cadeiras pode usar o Tá Combinado para manter o catálogo e as agendas da equipe atualizados a partir do mesmo painel.',
        'benefits': [
            ('Organize o catálogo por profissional', 'Associe os serviços aos barbeiros que os executam e cadastre preço e duração para cada oferta.'),
            ('Consulte os horários da equipe', 'Filtre a agenda diária por profissional para acompanhar a ocupação das cadeiras.'),
            ('Configure lembretes para a loja', 'Conecte o WhatsApp do estabelecimento e escolha a mensagem e a antecedência do lembrete.'),
        ],
    },
    'agenda-online-para-salao-de-beleza': {
        **SEGMENTS['salao-de-beleza'], 'title': 'Agenda online para salão de beleza',
    },
    'sistema-de-agendamento-para-dentistas': SEGMENTS['dentistas'],
    'sistema-de-agendamento-para-podologas': {
        **SEGMENTS['podologia'], 'title': 'Sistema de agendamento para podólogas',
        'label': 'Podólogas e podólogos',
    },
    'agendamento-online-para-esteticistas': {
        **SEGMENTS['estetica'], 'title': 'Agendamento online para esteticistas',
        'label': 'Esteticistas',
    },
    'agenda-online-autonomos': SEGMENTS['autonomos'],
    'sistema-de-agendamento-com-whatsapp': {
        'label': 'Agendamento com WhatsApp',
        'title': 'Sistema de agendamento com WhatsApp',
        'description': 'Compartilhe sua agenda pelo WhatsApp e envie confirmações e lembretes automáticos para reservas feitas pelo link do Tá Combinado.',
        'intro': 'Envie o link da sua agenda pelo WhatsApp. O cliente escolhe um horário disponível na página de reservas, e você acompanha o atendimento pelo painel.',
        'benefits': [
            ('Compartilhe o link na conversa', 'Envie a página do estabelecimento quando alguém perguntar pelos próximos horários. O cliente confere os serviços, escolhe um horário e informa nome e WhatsApp para reservar.'),
            ('Confirme novos agendamentos', 'Conecte o WhatsApp do estabelecimento e ative o envio de confirmações para avisar quando a reserva for registrada.'),
            ('Lembre o cliente antes do horário', 'Ative os lembretes, escolha a antecedência e personalize a mensagem que o cliente recebe antes do atendimento.'),
        ],
    },
}

BARBER_PHOTO = ('barbearia.webp', 'Barbeiro corta o cabelo de um cliente na barbearia')

NICHE_PHOTOS = {
    'sistema-de-agendamento-para-barbearia': BARBER_PHOTO,
    'agenda-online-para-barbeiros': BARBER_PHOTO,
    'software-para-barbearia': BARBER_PHOTO,
    'agenda-online-para-salao-de-beleza': ('salao.webp', 'Cabeleireira seca o cabelo de uma cliente no salão'),
    'sistema-de-agendamento-para-dentistas': ('dentistas.webp', 'Dentista consulta um tablet no consultório'),
    'sistema-de-agendamento-para-podologas': ('podologia.webp', 'Podóloga prepara a sala de atendimento'),
    'agendamento-online-para-esteticistas': ('estetica.webp', 'Esteticista organiza a sala de atendimento'),
    'agenda-online-autonomos': ('autonomos.webp', 'Profissional autônomo consulta um tablet no estúdio'),
    'sistema-de-agendamento-com-whatsapp': ('whatsapp.webp', 'Profissional consulta o celular no balcão'),
}

# Endereços publicados anteriormente continuam levando à página equivalente.
LEGACY_NICHES = {
    'agenda-online-barbearia': 'sistema-de-agendamento-para-barbearia',
    'agenda-online-salao-de-beleza': 'agenda-online-para-salao-de-beleza',
    'agenda-online-dentistas': 'sistema-de-agendamento-para-dentistas',
    'agenda-online-podologia': 'sistema-de-agendamento-para-podologas',
    'agenda-online-estetica': 'agendamento-online-para-esteticistas',
}
