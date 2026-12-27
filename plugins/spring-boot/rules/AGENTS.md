# Spring Boot conventions

Load the `spring-boot` skill before writing or changing Spring Boot code.

- Follow the `spring-boot` conventions (SB1–SB7): one `<Concept>Configuration`
  with `@Bean` methods per feature package, `*Settings` records with
  `.defaults.yaml` and `@YamlPropertySource`, constructor injection only, no
  Spring imports in domain code, and package-private visibility by default.
