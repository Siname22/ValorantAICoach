import { AfterViewInit, Directive, ElementRef, OnDestroy, Renderer2, effect, inject, input } from '@angular/core';
import { DemoLangService } from './demo-lang.service';

/** Bilingual accessible scrollable-table wrapper for DEMO-02 without touching src/app/*. */
@Directive({ selector: '[appDemoScrollableTable]', standalone: true })
export class DemoScrollableTableDirective implements AfterViewInit, OnDestroy {
  readonly tableName = input.required<string>({ alias: 'appDemoScrollableTable' });
  private readonly element = inject(ElementRef<HTMLElement>);
  private readonly renderer = inject(Renderer2);
  private readonly i18n = inject(DemoLangService);
  private observer?: ResizeObserver;
  private isScrollable = false;

  constructor() {
    effect(() => {
      void this.i18n.lang();
      void this.tableName();
      if (this.isScrollable) {
        this.applyAttributes();
      }
    });
  }

  ngAfterViewInit(): void {
    const wrapper = this.element.nativeElement;
    const update = (): void => {
      const scrollable = wrapper.scrollWidth > wrapper.clientWidth + 1;
      this.isScrollable = scrollable;
      if (scrollable) {
        this.applyAttributes();
      } else {
        for (const name of ['tabindex', 'role', 'aria-label', 'data-scrollable']) {
          this.renderer.removeAttribute(wrapper, name);
        }
      }
    };
    this.observer = new ResizeObserver(update);
    this.observer.observe(wrapper);
    const table = wrapper.querySelector('table');
    if (table) this.observer.observe(table);
    queueMicrotask(update);
  }

  ngOnDestroy(): void {
    this.observer?.disconnect();
  }

  private applyAttributes(): void {
    const wrapper = this.element.nativeElement;
    const hint = this.i18n.pick(
      'Scroll horizontally to view all columns.',
      'Desplaza horizontalmente para ver todas las columnas.'
    );
    this.renderer.setAttribute(wrapper, 'tabindex', '0');
    this.renderer.setAttribute(wrapper, 'role', 'region');
    this.renderer.setAttribute(wrapper, 'aria-label', `${this.tableName()}. ${hint}`);
    this.renderer.setAttribute(wrapper, 'data-scrollable', 'true');
  }
}
