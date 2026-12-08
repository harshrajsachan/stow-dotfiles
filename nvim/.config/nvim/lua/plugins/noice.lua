return {
  {
    'folke/noice.nvim',
    event = 'VeryLazy',

    dependencies = {
      'MunifTanjim/nui.nvim',
      'rcarriga/nvim-notify',
    },

    opts = {
      -- Command line
      cmdline = {
        enabled = true,
        view = 'cmdline',

        format = {
          cmdline = {
            pattern = '^:',
            icon = ':',
            lang = 'vim',
          },

          search_down = {
            kind = 'search',
            pattern = '^/',
            icon = ' ',
            lang = 'regex',
          },

          search_up = {
            kind = 'search',
            pattern = '^%?',
            icon = ' ',
            lang = 'regex',
          },

          filter = {
            pattern = '^:%s*!',
            icon = '$',
            lang = 'bash',
          },

          lua = {
            pattern = {
              '^:%s*lua%s+',
              '^:%s*lua%s*=%s*',
              '^:%s*=%s*',
            },
            icon = '',
            lang = 'lua',
          },

          help = {
            pattern = '^:%s*he?l?p?%s+',
            icon = '',
          },

          input = {
            view = 'cmdline',
            icon = '󰥻 ',
          },
        },
      },

      -- Messages
      messages = {
        enabled = true,
        view = 'notify',
        view_error = 'notify',
        view_warn = 'notify',
        view_history = 'messages',
        view_search = false,
      },

      -- Completion menu
      popupmenu = {
        enabled = true,
        backend = 'nui',
      },

      -- Notifications
      notify = {
        enabled = true,
        view = 'notify',
      },

      -- Views
      views = {
        cmdline = {
          position = {
            row = '100%',
            col = 0,
          },

          size = {
            width = '100%',
            height = 1,
          },

          border = {
            style = 'none',
            padding = { 0, 0 },
          },

          win_options = {
            winblend = 0,
            winhighlight = 'Normal:Normal',
          },
        },
      },

      -- LSP
      lsp = {
        progress = {
          enabled = true,
          format = 'lsp_progress',
          format_done = 'lsp_progress_done',
          throttle = 1000 / 30,
          view = 'mini',
        },

        hover = {
          enabled = true,
          silent = false,
        },

        signature = {
          enabled = true,

          auto_open = {
            enabled = true,
            trigger = true,
            luasnip = true,
            throttle = 50,
          },
        },

        message = {
          enabled = true,
          view = 'notify',
        },

        documentation = {
          view = 'hover',

          opts = {
            lang = 'markdown',
            replace = true,
            render = 'plain',
            format = { '{message}' },

            win_options = {
              concealcursor = 'n',
              conceallevel = 3,
            },
          },
        },

        override = {
          ['vim.lsp.util.convert_input_to_markdown_lines'] = true,
          ['vim.lsp.util.stylize_markdown'] = true,
          ['cmp.entry.get_documentation'] = true,
        },
      },

      -- Presets
      presets = {
        bottom_search = true,
        command_palette = false,
        long_message_to_split = true,
        inc_rename = false,
        lsp_doc_border = false,
      },

      -- Health checks
      health = {
        checker = true,
      },

      throttle = 1000 / 30,

      routes = {},
      status = {},
      format = {},
    },
  },
}
