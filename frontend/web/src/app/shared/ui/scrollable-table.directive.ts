import { LanguageService } from '../../core/i18n/language.service';
import {
  AfterViewInit,
  Directive,
  effect,
  ElementRef,
  inject,
  input,
  OnDestroy,
  Renderer2,
} from '@angular/core';

/** Makes a table wrapper a keyboard scroll stop only while it actually overflows. */
@Directive({ selector: '[appScrollableTable]', standalone: true })
export class ScrollableTableDirective implements AfterViewInit, OnDestroy {
  readonly tableName = input.required<string>({ alias: 'appScrollableTable' });
  private readonly element = inject(ElementRef<HTMLElement>);
  private readonly renderer = inject(Renderer2);
  private readonly language = inject(LanguageService);
  private refresh?: () => void;

  constructor() {
    effect(() => {
      this.language.lang();
      this.tableName();
      this.refresh?.();
    });
  }

  private observer?: ResizeObserver;

  ngAfterViewInit(): void {
    const wrapper = this.element.nativeElement;
    const update = (): void => {
      const scrollable = wrapper.scrollWidth > wrapper.clientWidth + 1;
      if (scrollable) {
        this.renderer.setAttribute(wrapper, 'tabindex', '0');
        this.renderer.setAttribute(wrapper, 'role', 'region');
        this.renderer.setAttribute(
          wrapper,
          'aria-label',
          `${this.tableName()}. ${this.language.text('Desplaza horizontalmente para ver todas las columnas.', 'Scroll horizontally to view all columns.')}`
        );
        this.renderer.setAttribute(wrapper, 'data-scrollable', 'true');
      } else {
        for (const name of ['tabindex', 'role', 'aria-label', 'data-scrollable']) {
          this.renderer.removeAttribute(wrapper, name);
        }
      }
    };
    this.refresh = update;
    this.observer = new ResizeObserver(update);
    this.observer.observe(wrapper);
    const table = wrapper.querySelector('table');
    if (table) this.observer.observe(table);
    queueMicrotask(update);
  }

  ngOnDestroy(): void {
    this.observer?.disconnect();
  }
}
