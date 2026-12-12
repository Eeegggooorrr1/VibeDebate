export interface AIRefusal {
  title: string;
  message: string;
}

const refusedTopic = "Подтема отклонена";
const refusedDebate = "Дебаты не созданы";
const refusals: Record<string, AIRefusal> = {
  ai_content_blocked: {
    title: "Запрос отклонён",
    message:
      "Запрос или ответ ограничен правилами сервиса. Выберите другую тему или формулировку.",
  },
  debate_setup_topic: {
    title: refusedDebate,
    message: "Укажите тему, вопрос или тезис, о котором можно поспорить.",
  },
  debate_setup_user_position: {
    title: refusedDebate,
    message: "Уточните, какую позицию вы занимаете по этой теме.",
  },
  debate_setup_opponent_position: {
    title: refusedDebate,
    message: "Укажите позицию оппонента по этой теме.",
  },
  debate_setup_no_disagreement: {
    title: refusedDebate,
    message: "Позиции совпадают по смыслу. Уточните, в чём стороны расходятся.",
  },
  chat_topic_not_debatable: {
    title: refusedTopic,
    message: "Укажите тезис или вопрос для обсуждения в этих дебатах.",
  },
  chat_topic_unrelated: {
    title: refusedTopic,
    message:
      "Эта подтема не связана с текущими дебатами. Попробуйте другой ракурс.",
  },
  chat_topic_position_conflict: {
    title: refusedTopic,
    message:
      "Тезис противоречит позиции выбранной стороны. Переформулируйте подтему.",
  },
};

const listeners = new Set<(refusal: AIRefusal) => void>();

export function findAIRefusal(code?: string): AIRefusal | undefined {
  if (code && Object.hasOwn(refusals, code)) return refusals[code];
}

export function publishAIRefusal(code?: string) {
  const refusal = findAIRefusal(code);
  if (refusal) listeners.forEach((listener) => listener(refusal));
}

export function subscribeToAIRefusals(listener: (refusal: AIRefusal) => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
