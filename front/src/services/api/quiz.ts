import apiClient from './index'

export interface TestCorrection {
  test_id: number
  questions: { question_id: number; correct_options: number[] }[]
}

/** Bonnes réponses d'un quiz : disponibles une fois réussi ou toutes les tentatives utilisées. */
export const getTestCorrection = async (courseId: number, testId: number): Promise<TestCorrection> => {
  const response = await apiClient.get<TestCorrection>(`/courses/${courseId}/tests/${testId}/correction`)
  return response.data
}
