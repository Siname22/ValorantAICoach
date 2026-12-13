import { computed, DOCUMENT, inject, Injectable, signal } from '@angular/core';
import { I18N_EN } from './en';
import { I18N_ES, type I18nDictionary } from './es';

export type Language = 'es' | 'en';
const PREFERENCE = 'siname.language';

@Injectable({ providedIn: 'root' })
export class LanguageService {
  private readonly document = inject(DOCUMENT);
  private readonly language = signal<Language>('es');
  readonly lang = this.language.asReadonly();
  readonly dictionary = computed<I18nDictionary>(() => (this.lang() === 'en' ? I18N_EN : I18N_ES));

  constructor() {
    try {
      if (this.document.defaultView?.localStorage.getItem(PREFERENCE) === 'en') {
        this.language.set('en');
      }
    } catch {
      // Storage can be disabled. Keep the in-memory default.
    }
    this.document.documentElement.lang = this.lang();
  }

  matchResult(result: string): string {
    const labels = this.dictionary().bento.matchesCard;
    switch (result) {
      case 'Victory': return labels.victory;
      case 'Defeat': return labels.defeat;
      case 'Draw': return this.text('= Empate', '= Draw');
      default: return this.text('Sin resultado', 'Unknown result');
    }
  }

  setLanguage(value: Language): void {
    this.language.set(value);
    this.document.documentElement.lang = value;
    try {
      this.document.defaultView?.localStorage.setItem(PREFERENCE, value);
    } catch {
      // The preference still applies until the next reload.
    }
  }

  text(es: string, en: string): string {
    return this.lang() === 'en' ? en : es;
  }

  /** Keep transient messages reactive without replaying the request on language changes.
   * Passing one value preserves external text verbatim, including API error details. */
  message<T extends string | null>(initial: T) {
    const pair = signal({ es: initial, en: initial });
    return Object.assign(
      computed(() => pair()[this.lang()]),
      {
        set: (es: T, en: T = es): void => pair.set({ es, en }),
      }
    );
  }
}
