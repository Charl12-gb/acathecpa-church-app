import { defineStore } from 'pinia'
import apiClient from '../services/api'
import { getApiErrorMessage } from '../services/api/errors'
import { CourseTest } from '../types/api'

export const useCourseStore = defineStore('course', {
  state: () => ({
    loading: false,
    error: '',
    currentCourse: null as any,
    currentTest: null as CourseTest | null,
  }),
  actions: {
    // Get course details
    async getCourse(courseId: number) {
      this.loading = true
      this.error = ''

      try {
        const response = await apiClient.get(`/courses/${courseId}`)
        this.currentCourse = response.data
      } catch (err: any) {
        this.error = getApiErrorMessage(err, "Impossible de charger ce cours.")
        throw this.error
      } finally {
        this.loading = false
      }
    },

    // Get test details
    async getTest(testId: number) {
      this.loading = true
      this.error = ''

      try {
        const response = await apiClient.get(`/courses/tests/${testId}`)
        this.currentTest = response.data
      } catch (err: any) {
        this.error = getApiErrorMessage(err, "Impossible de charger ce quiz.")
        throw this.error
      } finally {
        this.loading = false
      }
    },

    // Save test
    async saveTest(_courseId: number, sectionId: number | null, test: CourseTest) {
      this.loading = true
      this.error = ''

      try {
        const response = await apiClient.post(`/courses/sections/${sectionId}/tests/`, test)
        return response.data
      } catch (err: any) {
        this.error = getApiErrorMessage(err, "Le quiz n'a pas pu être enregistré.")
        throw this.error
      } finally {
        this.loading = false
      }
    },

    // Mark lesson as completed
    async completedLesson(courseId: number, lessonId: number) {
      this.loading = true
      this.error = ''
      
      try {
        await apiClient.post(`/courses/${courseId}/lessons/${lessonId}/complete`)

        if (this.currentCourse) {
          // Update local state
          this.currentCourse.sections.forEach((section: any) => {
            section.lessons.forEach((lesson: any) => {
              if (lesson.id === lessonId) {
                lesson.is_completed = true
              }
            })
          })
        }
      } catch (err: any) {
        this.error = getApiErrorMessage(err, "Impossible d'enregistrer la leçon.")
        throw this.error
      } finally {
        this.loading = false
      }
    },

    // Submit test answers
    async submitTest(courseId: number, testId: number, answers: any[]) {
      this.loading = true
      this.error = ''

      try {
        const response = await apiClient.post(`/courses/${courseId}/tests/${testId}/attempt`, { answers })
        return response.data
      } catch (err: any) {
        this.error = getApiErrorMessage(err, "Vos réponses n'ont pas pu être envoyées.")
        throw this.error
      } finally {
        this.loading = false
      }
    }
  }
})
